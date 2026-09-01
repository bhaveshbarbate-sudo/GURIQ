# GURIQ Row Level Security (RLS) Implementation Architecture Decision

## Problem Statement
GURIQ requires Row Level Security (RLS) as a defense-in-depth measure to prevent unauthorized data access even if authentication/authorization layers are bypassed. The current implementation has no RLS policies despite having user_id foreign keys on all relevant tables.

## Key Architectural Constraints
1. **Authentication Method**: GURIQ uses application-level JWT authentication (not Supabase Auth), so `auth.uid()` cannot be used
2. **Connection Pooling**: Application connects to Supabase PostgreSQL via connection pooler - identity must not leak between requests
3. **Transaction Safety**: Identity must be scoped to transaction and automatically cleaned up
4. **Fail-Closed**: Missing or invalid user context must deny access, not grant it
5. **Backward Compatibility**: Existing API authorization must remain intact (RLS is defense-in-depth)

## Solution Overview
Use **transaction-local PostgreSQL session variables** via `SET LOCAL app.current_user_id = <user_id>` to provide user identity to RLS policies. This approach ensures:
- Identity is available only for the duration of a database transaction
- Automatic cleanup on transaction commit/rollback prevents connection pooling leaks
- Fail-closed behavior when no user context is set
- Minimal performance impact

## Implementation Approach

### 1. Identity Propagation Mechanism
After JWT validation in `get_current_user` dependency, set the user ID as a transaction-local session variable before any database queries execute.

### 2. Session Variable Management
- **Variable Name**: `app.current_user_id`
- **Scope**: Transaction-local (`SET LOCAL`)
- **Data Type**: Integer (matches `users.id` column)
- **Lifecycle**: 
  - Set at start of transaction after authentication
  - Automatically cleared on transaction end (COMMIT/ROLLBACK)
  - NULL/empty when no authenticated context exists

### 3. RLS Policy Design
For each user-specific table, create policies that check:
```sql
(current_setting('app.current_user_id')::int) = user_id
```

With proper handling for NULL/empty values to ensure fail-closed behavior.

### 4. Integration Points
Modify the database session creation to automatically set the user context when available. Since session creation happens in multiple places, we'll create a utility function that:
1. Takes a SQLAlchemy Session
2. Sets the user_id context if available from request state
3. Is called whenever a new session is created for user-specific operations

### 5. Request State Pattern
Use FastAPI request state to pass the authenticated user ID from dependencies to session creation points:
1. `get_current_user` validates JWT and stores user ID in `request.state.user_id`
2. Session creation utility reads from `request.state.user_id` to set `app.current_user_id`
3. Fallback to denying access if no user ID is available

## Detailed Implementation

### Step 1: Modify get_current_user to Store User ID in Request State
```python
# In app/core/dependencies.py
def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> User:
    # ... existing validation logic ...
    user_id = int(subject)
    
    # Store user ID in request state for session context
    request.state.user_id = user_id
    
    # ... rest of existing logic ...
```

### Step 2: Create Session Context Utility
```python
# In app/database/session.py or new utils file
def set_user_context(session: Session, user_id: Optional[int] = None) -> None:
    """Set the PostgreSQL session variable for RLS."""
    if user_id is not None:
        session.execute(text("SET LOCAL app.current_user_id = :user_id"), 
                       {"user_id": user_id})
    else:
        # Clear any existing user context (fail-closed)
        session.execute(text("SET LOCAL app.current_user_id = ''"))
```

### Step 3: Modify get_db to Use Request State
```python
# In app/core/dependencies.py
def get_db(request: Request) -> Generator[Session, None, None]:
    session = SessionLocal()
    try:
        # Set user context if available from authentication
        user_id = getattr(request.state, 'user_id', None)
        set_user_context(session, user_id)
        yield session
    finally:
        session.close()
```

### Step 4: Update All Session Creation Points
Update all direct `SessionLocal()` calls to use the new pattern, or create a wrapper that handles context setting.

### Step 5: Create RLS Migration
Generate Alembic migration that:
1. Enables RLS on all user-specific tables
2. Creates appropriate policies using the session variable approach
3. Handles INSERT, SELECT, UPDATE, DELETE operations correctly

## Tables Requiring RLS
All tables containing user-specific data:
- users (already partially enabled, needs policies)
- profiles
- memory_nodes
- memory_edges
- memory_overlays
- refresh_tokens (already partially enabled, needs policies)
- missions
- mission_attempts
- reflections
- conversations
- messages
- ai_evaluations
- roadmaps
- roadmap_phases
- user_stats
- user_achievements
- user_progress
- weekly_reviews

## Connection Pool Safety Verification
The SET LOCAL approach ensures:
1. Transaction A sets user_id = 123, performs queries, commits
2. Transaction B (on same connection) starts with clean state (no user_id set)
3. Even if Transaction B forgets to set user_id, RLS policies will deny access (fail-closed)
4. No identity leakage between requests

## Performance Impact
- Minimal: One additional SET LOCAL statement per transaction
- No query plan changes as policies use simple equality check
- Session variable lookup is extremely fast in PostgreSQL

## Fail-Closed Behavior
- When no user context is set: `current_setting('app.current_user_id')` returns empty string
- Casting empty string to integer raises error, causing policy to evaluate to FALSE
- Alternative: Use `NULLIF(current_setting('app.current_user_id'), '')::int IS NOT NULL AND ...` for explicit null handling
- Either approach results in access denial when no authenticated context exists

## Service Layer Considerations
Service functions that create their own sessions (like in persistence modules) must also:
1. Accept user_id parameter or retrieve it from context
2. Call set_user_context() on their sessions
3. This ensures background operations and direct service calls also respect RLS

## Migration Strategy
1. Create Alembic migration to enable RLS and create policies
2. Update session management code to set user context
3. Verify all code paths properly set context before queries
4. Test connection pooling isolation scenario
5. Run existing test suite to ensure no regressions

## Testing Requirements
1. Verify authenticated users can access their own data
2. Verify authenticated users cannot access other users' data
3. Verify unauthenticated requests are denied access to user data
4. Verify connection pooling isolation (User A's context doesn't leak to User B)
5. Verify transaction rollback properly clears context
6. Verify service layer functions work correctly with RLS
7. Verify existing API authorization still functions (defense-in-depth)

## Files to Modify
1. `app/core/dependencies.py` - Modify get_current_user and get_db
2. `app/database/session.py` or new utils file - Add set_user_context utility
3. All service files using direct SessionLocal() - Update to use context-aware session creation
4. Alembic migration - Create RLS policies and enable RLS on tables

This approach provides robust, connection-pool-safe RLS that integrates cleanly with GURIQ's existing authentication architecture while maintaining fail-closed security properties.
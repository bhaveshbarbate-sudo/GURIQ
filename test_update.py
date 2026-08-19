import sys
sys.path.insert(0, 'backend')

from app.main import app
from app.modules.ai.persistence import get_user_conversations, update_conversation_title
from app.modules.users.models import User
from app.core.dependencies import get_db

db = next(get_db())
user = db.query(User).first()

# Test update title
updated = update_conversation_title(db, user, 1, 'Test Conversation')
print('Updated title:', updated.title)

# Test get conversations again
convs = get_user_conversations(db, user)
for c in convs:
    print('  ID:', c.id, 'Title:', c.title)

db.close()
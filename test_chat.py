import sys
sys.path.insert(0, 'backend')

from app.main import app
from app.modules.ai.persistence import get_user_conversations, get_conversation_messages
from app.modules.users.models import User
from app.core.dependencies import get_db

db = next(get_db())
user = db.query(User).first()
convs = get_user_conversations(db, user)
print('Conversations:', len(convs))
for c in convs:
    print(f'  ID: {c.id}, Title: {c.title}, Updated: {c.updated_at}')
    msgs = get_conversation_messages(db, user, c.id)
    print(f'  Messages: {len(msgs)}')
    for m in msgs:
        print(f'    {m.role}: {m.content[:50]}')
db.close()
import security
from user_models import UserRecord


def _auth(user: UserRecord) -> dict[str, str]:
    return {"Authorization": f"Bearer {security.create_access_token(user.id)}"}

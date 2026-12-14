"""배포 서버(Replit 의 gunicorn)가 앱을 실행할 때 쓰는 파일. 내 컴퓨터에서는 app.py 를 실행하면 된다."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from app import app as application  # noqa: E402  (배포 서버는 'application' 이라는 이름을 찾는다)

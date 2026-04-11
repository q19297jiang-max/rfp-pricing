import sys
sys.path.insert(0, '/Users/stevenjiang/workspace/ai/project/rfp-pricing-platform/backend')

from app.core.database import init_db
from app.models import *  # Import all models so they're registered with Base

init_db()
print("Database initialized successfully!")

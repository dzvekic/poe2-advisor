import os

# Keep a developer's local .env (league, character) out of the tests.
os.environ["POE2_NO_DOTENV"] = "1"

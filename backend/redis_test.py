import os
import redis
from dotenv import load_dotenv

load_dotenv()

try:
    r = redis.Redis(
        host=os.getenv("REDIS_HOST"),
        port=int(os.getenv("REDIS_PORT")),
        username=os.getenv("REDIS_USERNAME"),
        password=os.getenv("REDIS_PASSWORD"),
        decode_responses=True,
        
    )

    r.ping()
    print("Redis Connected Successfully!")

except Exception as e:
    print("Redis Connection Failed:", e)
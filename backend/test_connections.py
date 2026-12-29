from database import engine, mongo_client, redis_client
from sqlalchemy import text
import uuid

print("\n--- TrustShare Database Operations Test ---")

# 1. PostgreSQL: Read table data
with engine.connect() as connection:
    result = connection.execute(
        text("SELECT COUNT(*) FROM users")
    )
    print("PostgreSQL users table:", result.scalar(), "records")

# 2. MongoDB: Insert, read and delete a test activity
test_id = str(uuid.uuid4())

mongo_db = mongo_client["trustshare_logs"]
collection = mongo_db["activities"]

collection.insert_one({
    "test_id": test_id,
    "action": "connection_test"
})

record = collection.find_one({"test_id": test_id})
print("MongoDB insert/read:", "SUCCESS" if record else "FAILED")

collection.delete_one({"test_id": test_id})

# 3. Redis: Set, read and delete a test value
key = "trustshare:test:" + test_id

redis_client.set(key, "working")
value = redis_client.get(key)

print("Redis set/read:", "SUCCESS" if value == "working" else "FAILED")

redis_client.delete(key)

print("\nDatabase operations test completed.")
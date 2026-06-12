from fastapi import FastAPI, HTTPException, status, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, EmailStr
from typing import List, Optional
from datetime import datetime
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker, declarative_base
from sqlalchemy import Column, String, DateTime, Index, select, delete, Integer
import uuid
import pika
import json
import redis
import logging
import os

# Environment Setup
RABBITMQ_HOST = os.getenv("RABBITMQ_HOST", "rabbitmq")
REDIS_HOST = os.getenv("REDIS_HOST", "redis")
FALLBACK_DB_URL = "postgresql+asyncpg://user:password@db/usermanagement_db"
DATABASE_URL = os.environ.get("DATABASE_URL") or FALLBACK_DB_URL
REPLICA_DB_URL = os.environ.get("REPLICA_URL") or DATABASE_URL

# Database Setup
engine = create_async_engine(DATABASE_URL, echo=True) # Added echo for debugging
AsyncSessionLocal = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
Base = declarative_base()

# Routing sessions
AsyncSessionPrimary = AsyncSessionLocal
AsyncSessionReplica = sessionmaker(create_async_engine(REPLICA_DB_URL), class_=AsyncSession, expire_on_commit=False)

# Logging setup
logging.basicConfig(level=logging.INFO, format='{"time": "%(asctime)s", "level": "%(levelname)s", "message": "%(message)s"}')
logger = logging.getLogger("usermanagement")

app = FastAPI(title="User Management")
cache = redis.Redis(host=REDIS_HOST, port=6379, db=0, decode_responses=True)

# Models
class UserTable(Base):
    __tablename__ = "users"
    id = Column(String, primary_key=True)
    username = Column(String, nullable=False)
    email = Column(String, unique=True, nullable=False)
    role = Column(String)
    created_at = Column(DateTime, default=datetime.utcnow)
    total_posts = Column(Integer, default=0)
    last_login_ip = Column(String)
    __table_args__ = (Index('ix_user_email', 'email'),)

class UserBase(BaseModel):
    username: str
    email: EmailStr
    role: str = "user"
    total_posts: Optional[int] = 0
    last_login_ip: Optional[str] = None

class UserResponse(UserBase):
    id: str
    created_at: datetime
    total_posts: int
    last_login_ip: Optional[str]
    class Config:
        from_attributes = True

# Helper: RabbitMQ Dispatch
def send_notification_event(user_data):
    connection = pika.BlockingConnection(pika.ConnectionParameters(host=RABBITMQ_HOST))
    channel = connection.channel()
    channel.queue_declare(queue='user_notifications')
    channel.basic_publish(exchange='', routing_key='user_notifications', body=json.dumps(user_data))
    connection.close()

# CREATE: POST 
@app.post("/v1/users", status_code=status.HTTP_201_CREATED, response_model=UserResponse)
async def create_user(user_in: UserBase):
    async with AsyncSessionLocal() as session:
        result = await session.execute(select(UserTable).where(UserTable.email == user_in.email))
        if result.scalar_one_or_none():
            raise HTTPException(status_code=409, detail="Email already registered")
        
        new_user = UserTable(
            id=str(uuid.uuid4()),
            **user_in.model_dump(),
            created_at=datetime.utcnow()
        )
        session.add(new_user)
        await session.commit()
        await session.refresh(new_user)

    try:
        send_notification_event({"email": new_user.email, "username": new_user.username})
    except Exception as e:
        logger.error(f"RabbitMQ Error: {e}")

    return new_user

# READ: Get User 
@app.get("/v1/users/{user_id}", response_model=UserResponse)
async def get_user(user_id: str): 
    logger.info(f"Checking cache for user_id: {user_id}")
    cached = cache.get(f"user:{user_id}") 

    if cached:
        logger.info(f"CACHE_HIT: user_id={user_id}")
        return json.loads(cached) 
    
    logger.info(f"CACHE_MISS: user_id={user_id}. Fetching from REPLICA...")

    async with AsyncSessionReplica() as session:
        result = await session.execute(select(UserTable).where(UserTable.id == user_id)) 
        user = result.scalar_one_or_none() 
        
        if not user: 
            raise HTTPException(status_code=404, detail="User not found")
        
        # Convert to dict for caching 
        user_data = {
            "id": user.id, 
            "username": user.username, 
            "email": user.email, 
            "role": user.role, 
            "created_at": user.created_at.isoformat(),
            "total_posts": user.total_posts,     
            "last_login_ip": user.last_login_ip
        } 
        
        cache.setex(f"user:{user_id}", 60, json.dumps(user_data))
        return user_data 

# DELETE 
@app.delete("/v1/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(user_id: str):
    async with AsyncSessionLocal() as session:
        result = await session.execute(select(UserTable).where(UserTable.id == user_id))
        if not result.scalar_one_or_none():
            raise HTTPException(status_code=404, detail="User not found")
        
        await session.execute(delete(UserTable).where(UserTable.id == user_id))
        await session.commit()
        cache.delete(f"user:{user_id}")
    return None

# Health Check
@app.get("/health")
async def health_check():
    try:
        cache.ping()
        return {"status": "healthy", "services": {"redis": "online", "database": "online"}}
    except:
        return {"status": "degraded", "services": {"redis": "offline"}}

# Startup: Create tables
@app.on_event("startup")
async def startup():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
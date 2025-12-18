"""
霓虹闪避 (Neon Drift) - Backend API Server
FastAPI + SQLite + JWT Authentication
"""

from datetime import datetime, timedelta
from typing import Optional
import os

from fastapi import FastAPI, HTTPException, Depends, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from sqlalchemy import create_engine, Column, Integer, String, desc
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
from passlib.context import CryptContext
from jose import JWTError, jwt

# ===== Configuration =====
SECRET_KEY = os.getenv("SECRET_KEY", "neon-drift-secret-key-change-in-production")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_HOURS = 24

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./neon_drift.db")

# ===== Database Setup =====
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# ===== Models =====
class User(Base):
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    high_score = Column(Integer, default=0)

# Create tables
Base.metadata.create_all(bind=engine)

# ===== Pydantic Schemas =====
class AuthRequest(BaseModel):
    username: str
    password: str

class AuthResponse(BaseModel):
    token: str
    username: str
    high_score: int
    message: str

class ScoreSubmitRequest(BaseModel):
    score: int

class ScoreSubmitResponse(BaseModel):
    success: bool
    new_high_score: bool
    current_high_score: int
    message: str

class LeaderboardEntry(BaseModel):
    username: str
    high_score: int
    rank: int

# ===== Security =====
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
security = HTTPBearer()

def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)

def get_password_hash(password: str) -> str:
    return pwd_context.hash(password)

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    expire = datetime.utcnow() + (expires_delta or timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

def verify_token(token: str) -> Optional[str]:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub")
        return username
    except JWTError:
        return None

# ===== Dependencies =====
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
) -> User:
    token = credentials.credentials
    username = verify_token(token)
    
    if username is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="无效的认证令牌",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    user = db.query(User).filter(User.username == username).first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户不存在"
        )
    
    return user

# ===== FastAPI App =====
app = FastAPI(
    title="霓虹闪避 API",
    description="Neon Drift Game Backend API",
    version="1.0.0"
)

# CORS middleware - allow all origins for development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,  # Must be False when using wildcard origins
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
)

# ===== API Endpoints =====

@app.get("/")
async def root():
    return {"message": "霓虹闪避 API 服务运行中", "status": "ok"}


@app.post("/auth", response_model=AuthResponse)
async def authenticate(request: AuthRequest, db: Session = Depends(get_db)):
    """
    登录或注册用户
    - 如果用户名不存在，自动创建新用户
    - 如果用户名存在，验证密码
    """
    username = request.username.strip()
    password = request.password
    
    # Validate input
    if not username or len(username) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="用户名至少需要2个字符"
        )
    
    if not password or len(password) < 4:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="密码至少需要4个字符"
        )
    
    # Check if user exists
    user = db.query(User).filter(User.username == username).first()
    
    if user is None:
        # Create new user
        password_hash = get_password_hash(password)
        user = User(username=username, password_hash=password_hash, high_score=0)
        db.add(user)
        db.commit()
        db.refresh(user)
        
        token = create_access_token(data={"sub": user.username})
        return AuthResponse(
            token=token,
            username=user.username,
            high_score=user.high_score,
            message="注册成功，欢迎新玩家！"
        )
    else:
        # Verify password
        if not verify_password(password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="密码错误"
            )
        
        token = create_access_token(data={"sub": user.username})
        return AuthResponse(
            token=token,
            username=user.username,
            high_score=user.high_score,
            message="登录成功，欢迎回来！"
        )


@app.get("/leaderboard", response_model=list[LeaderboardEntry])
async def get_leaderboard(db: Session = Depends(get_db)):
    """
    获取排行榜前10名
    """
    users = db.query(User).order_by(desc(User.high_score)).limit(10).all()
    
    return [
        LeaderboardEntry(
            username=user.username,
            high_score=user.high_score,
            rank=index + 1
        )
        for index, user in enumerate(users)
    ]


@app.post("/submit", response_model=ScoreSubmitResponse)
async def submit_score(
    request: ScoreSubmitRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    提交分数
    - 需要有效的JWT令牌
    - 只有高于当前最高分才会更新
    - 基础防作弊：分数必须为正数且合理范围内
    """
    score = request.score
    
    # Basic anti-cheat validation
    if score < 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="无效的分数"
        )
    
    # Check for unreasonably high scores (basic anti-cheat)
    # Max reasonable score: ~10 points/second for 30 minutes + lots of near misses
    MAX_REASONABLE_SCORE = 50000
    if score > MAX_REASONABLE_SCORE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="分数异常，提交被拒绝"
        )
    
    # Check if new high score
    if score > current_user.high_score:
        current_user.high_score = score
        db.commit()
        
        return ScoreSubmitResponse(
            success=True,
            new_high_score=True,
            current_high_score=score,
            message=f"新纪录！你的最高分已更新为 {score}"
        )
    else:
        return ScoreSubmitResponse(
            success=True,
            new_high_score=False,
            current_high_score=current_user.high_score,
            message=f"分数已记录，当前最高分：{current_user.high_score}"
        )


# ===== Run Server =====
if __name__ == "__main__":
    import uvicorn
    print("启动霓虹闪避后端服务器...")
    print("API文档: http://localhost:8000/docs")
    uvicorn.run(app, host="0.0.0.0", port=8000)

import os,uuid,datetime as dt,pathlib,mimetypes,collections,secrets,hashlib,io,asyncio
from urllib.parse import quote
import pyotp
from contextlib import asynccontextmanager
from typing import Optional
from dotenv import load_dotenv
from fastapi import FastAPI,Depends,HTTPException,UploadFile,File,Form,Request
from fastapi.responses import Response,RedirectResponse
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import and_
from starlette.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer,HTTPAuthorizationCredentials
from sqlalchemy import create_engine,Column,Integer,String,Boolean,DateTime,ForeignKey,func,or_
from sqlalchemy.orm import declarative_base,sessionmaker,relationship,Session
from pydantic import BaseModel,Field,field_validator
import re
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError,VerificationError
import jwt
ROOT=pathlib.Path(__file__).resolve().parents[1];load_dotenv(ROOT/'.env')
from . import storage, integrations
UPLOAD=storage.UPLOAD
DATABASE_URL=os.getenv('DATABASE_URL','sqlite:///'+str(storage.DATA/'trustshare.db'))
engine=create_engine(DATABASE_URL,connect_args={'check_same_thread':False} if DATABASE_URL.startswith('sqlite') else {},pool_pre_ping=True)
SessionLocal=sessionmaker(bind=engine);Base=declarative_base();ph=PasswordHasher()
SECRET=os.getenv('JWT_SECRET','');ALGORITHM='HS256';MAX_SIZE=10*1024*1024
ALLOWED={'.pdf','.txt','.png','.jpg','.jpeg','.doc','.docx','.xls','.xlsx','.csv','.zip','.ppt','.pptx'}
def now():return dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
class User(Base):
 __tablename__='users'
 id=Column(Integer,primary_key=True);full_name=Column(String(150),nullable=False);email=Column(String(255),unique=True,nullable=False,index=True);password_hash=Column(String,nullable=False);role=Column(String,default='user');is_active=Column(Boolean,default=True);must_change_password=Column(Boolean,default=False);created_at=Column(DateTime,default=now);organization_name=Column(String(150),default='');approval=Column(String(20),default='approved');mfa_secret=Column(String,nullable=True);pending_mfa=Column(String,nullable=True);recovery_hash=Column(String,nullable=True);mfa_last_step=Column(Integer,default=-1);oidc_subject=Column(String(255),unique=True,nullable=True)
class StoredFile(Base):
 __tablename__='files'
 id=Column(Integer,primary_key=True);owner_id=Column(Integer,ForeignKey('users.id'));original_filename=Column(String);stored_filename=Column(String);file_path=Column(String);file_size=Column(Integer);file_type=Column(String);uploaded_at=Column(DateTime,default=now);wrapped_key=Column(String,nullable=False);folder=Column(String(100),default='General');version=Column(Integer,default=1);parent_id=Column(Integer,nullable=True);sha256=Column(String(64))
class FileShare(Base):
 __tablename__='file_shares'
 id=Column(Integer,primary_key=True);file_id=Column(Integer,ForeignKey('files.id'));owner_id=Column(Integer,ForeignKey('users.id'));recipient_id=Column(Integer,ForeignKey('users.id'),nullable=True);external_email=Column(String(255),nullable=True);permission=Column(String,default='download');shared_at=Column(DateTime,default=now);is_active=Column(Boolean,default=True);expires_at=Column(DateTime,nullable=False);token_hash=Column(String(64),unique=True,index=True);reminded=Column(Boolean,default=False)
class Notification(Base):
 __tablename__='notifications'
 id=Column(Integer,primary_key=True);user_id=Column(Integer,ForeignKey('users.id'),nullable=False,index=True);kind=Column(String(50),nullable=False);message=Column(String(500),nullable=False);is_read=Column(Boolean,default=False);created_at=Column(DateTime,default=now)
class SecurityAlert(Base):
 __tablename__='security_alerts'
 id=Column(Integer,primary_key=True);user_id=Column(Integer,ForeignKey('users.id'),nullable=True,index=True);kind=Column(String(60),nullable=False);severity=Column(String(12),default='medium');message=Column(String(500),nullable=False);created_at=Column(DateTime,default=now)
class ActivityLog(Base):
 __tablename__='activity_logs'
 id=Column(Integer,primary_key=True);user_id=Column(Integer,ForeignKey('users.id'),nullable=True);action=Column(String);details=Column(String);timestamp=Column(DateTime,default=now)
class AuthSession(Base):
 __tablename__='auth_sessions'
 id=Column(String(64),primary_key=True);user_id=Column(Integer,ForeignKey('users.id'));expires_at=Column(DateTime,nullable=False);revoked=Column(Boolean,default=False)
class Membership(Base):
 __tablename__='memberships'
 id=Column(Integer,primary_key=True);org_id=Column(Integer,ForeignKey('users.id'));user_id=Column(Integer,ForeignKey('users.id'));status=Column(String(20),default='pending');created_at=Column(DateTime,default=now)
class Announcement(Base):
 __tablename__='announcements'
 id=Column(Integer,primary_key=True);org_id=Column(Integer,ForeignKey('users.id'));title=Column(String(150));message=Column(String(2000));priority=Column(String(20));file_id=Column(Integer,ForeignKey('files.id'),nullable=True);permission=Column(String(20),default='view');created_at=Column(DateTime,default=now)
class ResetToken(Base):
 __tablename__='reset_tokens'
 id=Column(Integer,primary_key=True);user_id=Column(Integer,ForeignKey('users.id'));token_hash=Column(String(64),unique=True);expires_at=Column(DateTime);used=Column(Boolean,default=False)
class OIDCTicket(Base):
 __tablename__='oidc_tickets'
 id=Column(String(64),primary_key=True);user_id=Column(Integer,ForeignKey('users.id'));expires_at=Column(DateTime)
def digest(value):return hashlib.sha256(value.encode()).hexdigest()
def db():
 s=SessionLocal()
 try:yield s
 finally:s.close()
def notify(s,uid,kind,message):
 if uid is not None:
  s.add(Notification(user_id=uid,kind=kind,message=message[:500]))
  user=s.get(User,uid)
  if user and kind in ('share','security','expiration','announcement','invite'):
   integrations.mail(user.email,'TrustShare: '+kind,message[:500])
def security_alert(s,uid,kind,severity,message):
 s.add(SecurityAlert(user_id=uid,kind=kind,severity=severity,message=message[:500]))
 if uid is not None:notify(s,uid,'security',message)
def log(s,u,a,d=''):
 event=ActivityLog(user_id=u,action=a,details=d[:500]);s.add(event);s.commit();s.refresh(event)
 integrations.mirror(activityout(event,s))
def notificationout(n):
 return dict(id=n.id,kind=n.kind,message=n.message,is_read=n.is_read,created_at=n.created_at.isoformat())
def alertout(a):
 return dict(id=a.id,user_id=a.user_id,kind=a.kind,severity=a.severity,message=a.message,created_at=a.created_at.isoformat())
def userout(u):return dict(id=u.id,full_name=u.full_name,email=u.email,role=u.role,is_active=u.is_active,must_change_password=u.must_change_password,created_at=u.created_at.isoformat(),organization_name=u.organization_name,approval=u.approval,mfa_enabled=bool(u.mfa_secret))
def fileout(f,s):
 owner=s.get(User,f.owner_id)
 return dict(id=f.id,owner_id=f.owner_id,owner_name=owner.full_name if owner else 'Deleted user',original_filename=f.original_filename,file_size=f.file_size,file_type=f.file_type,uploaded_at=f.uploaded_at.isoformat(),encrypted=True,folder=f.folder,version=f.version,parent_id=f.parent_id,sha256=f.sha256)
def activityout(a,s):
 u=s.get(User,a.user_id) if a.user_id else None
 return dict(id=a.id,user_id=a.user_id,user_email=u.email if u else 'Unknown',action=a.action,details=a.details,timestamp=a.timestamp.isoformat())
def init():
 if not SECRET or SECRET=='REPLACE_WITH_RANDOM_SECRET':raise RuntimeError('Set a strong JWT_SECRET in backend/.env')
 storage.ring()
 Base.metadata.create_all(engine)
 from sqlalchemy import inspect,text
 if 'external_email' not in {c['name'] for c in inspect(engine).get_columns('file_shares')}:
  with engine.begin() as conn: conn.execute(text('ALTER TABLE file_shares ADD COLUMN external_email VARCHAR(255)'))
 # This release intentionally requires a fresh database (old files were plaintext).
 from sqlalchemy import inspect
 if 'wrapped_key' not in {c['name'] for c in inspect(engine).get_columns('files')}:
  raise RuntimeError('Old database detected. Back up your old project and use a fresh data directory.')
 with SessionLocal() as s:
  email=os.getenv('ADMIN_EMAIL','admin@trustshare.local').lower()
  if not s.query(User).filter_by(email=email).first():
   s.add(User(full_name='System Administrator',email=email,password_hash=ph.hash(os.getenv('ADMIN_PASSWORD','ChangeMe123!')),role='admin',must_change_password=True));s.commit()
@asynccontextmanager
async def lifespan(app):
 init()
 async def reminders():
  while True:
   try:await run_in_threadpool(expiry_reminders)
   except Exception:pass
   await asyncio.sleep(60)
 task=asyncio.create_task(reminders())
 try:yield
 finally:
  task.cancel()
  try:await task
  except asyncio.CancelledError:pass
app=FastAPI(title='TrustShare API',lifespan=lifespan)
app.add_middleware(CORSMiddleware,allow_origins=os.getenv('CORS_ORIGINS','http://localhost:5173,http://127.0.0.1:5173,http://localhost:5174,http://127.0.0.1:5174').split(','),allow_methods=['*'],allow_headers=['*'])
bearer=HTTPBearer(auto_error=False)
OIDC_ENABLED=bool(os.getenv('GOOGLE_CLIENT_ID') and os.getenv('GOOGLE_CLIENT_SECRET') and os.getenv('PUBLIC_BASE_URL'))
if OIDC_ENABLED:
 from authlib.integrations.starlette_client import OAuth
 from starlette.middleware.sessions import SessionMiddleware
 app.add_middleware(SessionMiddleware,secret_key=SECRET,same_site='lax',https_only=os.environ['PUBLIC_BASE_URL'].startswith('https://'),max_age=600)
 oauth=OAuth()
 oauth.register(name='google',client_id=os.environ['GOOGLE_CLIENT_ID'],client_secret=os.environ['GOOGLE_CLIENT_SECRET'],server_metadata_url='https://accounts.google.com/.well-known/openid-configuration',client_kwargs={'scope':'openid email profile','code_challenge_method':'S256'})

def current(c:Optional[HTTPAuthorizationCredentials]=Depends(bearer),s:Session=Depends(db)):
 if not c:raise HTTPException(401,'Please log in')
 try:data=jwt.decode(c.credentials,SECRET,algorithms=[ALGORITHM]);uid=int(data['sub'])
 except Exception:raise HTTPException(401,'Session expired or invalid')
 u=s.get(User,uid)
 if not u or not u.is_active or u.approval!='approved':raise HTTPException(403,'Account inactive or awaiting approval')
 session=s.get(AuthSession,data.get('jti'))
 if not session or session.revoked or session.user_id!=uid or session.expires_at<=now():raise HTTPException(401,'Session expired or logged out')
 return u
def ready(u=Depends(current)):
 if u.must_change_password:raise HTTPException(403,'Change your password before continuing')
 return u
def admin(u=Depends(ready)):
 if u.role!='admin':raise HTTPException(403,'Administrator only')
 return u
class EmailModel(BaseModel):
 @field_validator('email','recipient_email',check_fields=False)
 @classmethod
 def valid_email(cls,v):
  if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',v) or len(v)>254:raise ValueError('Enter a valid email address')
  return v.lower()
class Register(EmailModel):
 full_name:str=Field(min_length=2,max_length=150);email:str;password:str=Field(min_length=8,max_length=128);role:str='user';organization_name:str=Field(default='',max_length=150)
class Login(EmailModel):email:str;password:str=Field(max_length=128);otp:str='' ;role:Optional[str]=None
class PasswordChange(BaseModel):old_password:str;new_password:str=Field(min_length=8,max_length=128)
class ProfileUpdate(BaseModel):full_name:str=Field(min_length=2,max_length=150)
class ShareIn(EmailModel):file_id:int;recipient_email:str;permission:str='download';expires_hours:int=Field(default=24,ge=1,le=720)
class ExternalShareIn(BaseModel):file_id:int;permission:str='download';expires_hours:int=Field(default=24,ge=1,le=720)
class StatusIn(BaseModel):is_active:bool
class RoleIn(BaseModel):role:str
@app.post('/auth/register')
def register(x:Register,s:Session=Depends(db)):
 if x.role not in ('user','organization'):raise HTTPException(400,'Choose User or Organization')
 if x.role=='organization' and len(x.organization_name.strip())<2:raise HTTPException(400,'Organization name is required')
 if s.query(User).filter_by(email=x.email).first():raise HTTPException(409,'Email already registered')
 pending=x.role=='organization'
 u=User(full_name=x.full_name.strip(),email=x.email,password_hash=ph.hash(x.password),role=x.role,organization_name=x.organization_name.strip() if pending else '',approval='pending' if pending else 'approved',is_active=not pending)
 s.add(u);s.commit();s.refresh(u)
 if pending:
  for a in s.query(User).filter_by(role='admin',is_active=True):notify(s,a.id,'organization_request',f'{u.organization_name} requested approval.')
 log(s,u.id,'organization_register' if pending else 'register')
 return userout(u)
@app.post('/auth/login')
def login(x:Login,s:Session=Depends(db)):
 u=s.query(User).filter_by(email=x.email).first()
 if u and s.query(ActivityLog).filter(ActivityLog.user_id==u.id,ActivityLog.action=='failed_login',ActivityLog.timestamp>=now()-dt.timedelta(minutes=15)).count()>=10:
  raise HTTPException(429,'Too many failed attempts. Try again in 15 minutes.')
 try:valid=u is not None and ph.verify(u.password_hash,x.password)
 except (VerifyMismatchError,VerificationError):valid=False
 if valid and u.mfa_secret:
  if not x.otp:raise HTTPException(401,'Authenticator code required')
  valid=verify_otp(u,x.otp)
 if not valid:
  log(s,u.id if u else None,'failed_login',x.email)
  if u:
   failures=s.query(ActivityLog).filter(ActivityLog.user_id==u.id,ActivityLog.action=='failed_login',ActivityLog.timestamp>=now()-dt.timedelta(minutes=15)).count()
   if failures in (5,10):
    security_alert(s,u.id,'repeated_failed_login','high',f'{failures} failed login attempts in the last 15 minutes.');s.commit()
  raise HTTPException(401,'Incorrect email, password or authenticator code')
 if x.role and x.role!=u.role:raise HTTPException(403,'Choose the correct account type')
 if u.approval=='pending':raise HTTPException(403,'Organization registration is awaiting administrator approval')
 if u.approval=='rejected':raise HTTPException(403,'Organization registration was rejected')
 if not u.is_active:raise HTTPException(403,'Account inactive')
 return issue_session(u,s)
def issue_session(u,s):
 jti=secrets.token_urlsafe(32);expiry=now()+dt.timedelta(hours=8)
 s.add(AuthSession(id=jti,user_id=u.id,expires_at=expiry));log(s,u.id,'login')
 integrations.cache_session(jti,u.id,28800)
 token=jwt.encode({'sub':str(u.id),'jti':jti,'exp':expiry.replace(tzinfo=dt.timezone.utc)},SECRET,algorithm=ALGORITHM)
 return {'access_token':token,'token_type':'bearer','user':userout(u)}
@app.post('/auth/token')
def oauth_token(form:OAuth2PasswordRequestForm=Depends(),s:Session=Depends(db)):
 # First-party OAuth2-compatible token endpoint. MFA users use /auth/login with OTP.
 return login(Login(email=form.username,password=form.password),s)
@app.post('/auth/logout')
def logout(c:HTTPAuthorizationCredentials=Depends(bearer),u=Depends(current),s:Session=Depends(db)):
 jti=jwt.decode(c.credentials,SECRET,algorithms=[ALGORITHM])['jti']
 s.get(AuthSession,jti).revoked=True;integrations.cache_session(jti,u.id,0)
 log(s,u.id,'logout');return {'message':'Logged out'}

@app.get('/auth/me')
def me(u=Depends(current)):return userout(u)
@app.post('/auth/change-password')
def change_password(x:PasswordChange,c:HTTPAuthorizationCredentials=Depends(bearer),u=Depends(current),s:Session=Depends(db)):
 try:ph.verify(u.password_hash,x.old_password)
 except (VerifyMismatchError,VerificationError):raise HTTPException(400,'Current password is incorrect')
 if x.old_password==x.new_password:raise HTTPException(400,'Choose a different password')
 u.password_hash=ph.hash(x.new_password);u.must_change_password=False
 jti=jwt.decode(c.credentials,SECRET,algorithms=[ALGORITHM])['jti']
 s.query(AuthSession).filter(AuthSession.user_id==u.id,AuthSession.id!=jti).update({'revoked':True})
 s.commit();notify(s,u.id,'account','Your account password was changed.');s.commit();log(s,u.id,'password_change');return {'message':'Password updated'}
@app.patch('/users/me')
def update_profile(x:ProfileUpdate,u=Depends(ready),s:Session=Depends(db)):
 u.full_name=x.full_name.strip();s.commit();log(s,u.id,'profile_update');return userout(u)
@app.get('/users')
def recipients(u=Depends(ready),s:Session=Depends(db)):
 return [dict(id=x.id,full_name=x.full_name,email=x.email) for x in s.query(User).filter(User.id!=u.id,User.is_active==True,User.role.in_(['user','organization'])).all()]
@app.get('/files')
def my_files(u=Depends(ready),s:Session=Depends(db)):return [fileout(f,s) for f in s.query(StoredFile).filter_by(owner_id=u.id).order_by(StoredFile.uploaded_at.desc()).all()]
def valid_shares(s):
 return s.query(FileShare).filter(FileShare.is_active==True,FileShare.expires_at>now())
def org_access(s,u,f,download=False):
 if not u or u.role!='user':return False
 for a in s.query(Announcement).filter_by(file_id=f.id):
  org=s.get(User,a.org_id)
  if org and org.is_active and org.approval=='approved' and s.query(Membership).filter_by(org_id=a.org_id,user_id=u.id,status='active').first() and (not download or a.permission=='download'):
   return True
 return False
def allowed(s,u,f,download=False):
 if f.owner_id==u.id:return True
 owner=s.get(User,f.owner_id)
 if not owner or not owner.is_active:return False
 q=valid_shares(s).filter_by(file_id=f.id,recipient_id=u.id)
 if download:q=q.filter_by(permission='download')
 return bool(q.first()) or org_access(s,u,f,download)
def access_denied(s,u,fid):
 log(s,u.id,'unauthorized_access',f'File #{fid}')
 recent=s.query(ActivityLog).filter(ActivityLog.user_id==u.id,ActivityLog.action=='unauthorized_access',ActivityLog.timestamp>=now()-dt.timedelta(minutes=15)).count()
 if recent%3==0:
  security_alert(s,u.id,'unauthorized_access','high',f'{recent} unauthorized file access attempts in 15 minutes.');s.commit()
 raise HTTPException(403,'Access denied')
@app.post('/files')
def upload(file:UploadFile=File(...),folder:str=Form('General'),parent_id:Optional[int]=Form(None),u=Depends(ready),s:Session=Depends(db)):
 if u.role=='admin':raise HTTPException(403,'Administrators monitor metadata; use a member or organization account to upload')
 name=pathlib.PurePosixPath((file.filename or '').replace(chr(92),'/')).name
 if not name or len(name)>240 or pathlib.Path(name).suffix.lower() not in ALLOWED:raise HTTPException(400,'Unsupported file type')
 data=file.file.read(MAX_SIZE+1)
 if len(data)>MAX_SIZE:raise HTTPException(413,'File exceeds 10 MB limit')
 if not data:raise HTTPException(400,'Empty files are not allowed')
 ext=pathlib.Path(name).suffix.lower()
 if ext=='.pdf' and not data.startswith(b'%PDF-'):raise HTTPException(400,'Invalid PDF content')
 root_id=None;version=1
 if parent_id is not None:
  parent=s.get(StoredFile,parent_id)
  if not parent or parent.owner_id!=u.id:raise HTTPException(404,'Previous version not found')
  root_id=parent.parent_id or parent.id
  version=(s.query(func.max(StoredFile.version)).filter(or_(StoredFile.id==root_id,StoredFile.parent_id==root_id)).scalar() or 1)+1
  folder=parent.folder
  if ext!=parent.file_type:raise HTTPException(400,'New version must have the same file type')
 stored=uuid.uuid4().hex+'.enc'
 ciphertext,wrapped=storage.encrypt_bytes(data)
 storage.put(stored,ciphertext)
 try:
  f=StoredFile(owner_id=u.id,original_filename=name,stored_filename=stored,file_path=stored,file_size=len(data),file_type=ext,wrapped_key=wrapped,folder=folder.strip()[:100] or 'General',version=version,parent_id=root_id,sha256=hashlib.sha256(data).hexdigest())
  s.add(f);s.commit();s.refresh(f)
 except Exception:
  storage.remove(stored);raise
 notify(s,u.id,'upload',f'Encrypted file uploaded: {name}');log(s,u.id,'upload',name)
 return fileout(f,s)
@app.get('/files/{fid}')
def file_details(fid:int,u=Depends(ready),s:Session=Depends(db)):
 f=s.get(StoredFile,fid)
 if not f or not allowed(s,u,f):access_denied(s,u,fid)
 return fileout(f,s)
class ExternalActor:
 id=None
 email='external-link-user'

def content_response(f,u,s,preview=False):
 if preview:
  media={'.pdf':'application/pdf','.png':'image/png','.jpg':'image/jpeg','.jpeg':'image/jpeg','.txt':'text/plain','.csv':'text/plain'}.get(f.file_type)
  if not media:raise HTTPException(415,'Preview supports PDF, images and text files')
 else:media='application/octet-stream'
 try:
  plain=storage.decrypt_bytes(storage.get(f.stored_filename),f.wrapped_key)
 except Exception:
  security_alert(s,u.id,'storage_integrity','high','File could not be decrypted or retrieved.');s.commit()
  raise HTTPException(503,'Encrypted file unavailable or integrity check failed')
 action='preview' if preview else 'download'
 if f.owner_id!=u.id:notify(s,f.owner_id,action,f'{f.original_filename} {action} by {u.email}')
 log(s,u.id,action,f.original_filename)
 if not preview and u.id is not None:
  count=s.query(ActivityLog).filter(ActivityLog.user_id==u.id,ActivityLog.action=='download',ActivityLog.timestamp>=now()-dt.timedelta(minutes=10)).count()
  if count and count%20==0:
   security_alert(s,u.id,'download_spike','medium',f'{count} downloads in 10 minutes');s.commit()
 disposition=('inline' if preview else 'attachment')+"; filename*=UTF-8''"+quote(f.original_filename,safe='')
 return Response(plain,media_type=media,headers={'Content-Disposition':disposition,'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})
@app.get('/files/{fid}/download')
def download(fid:int,u=Depends(ready),s:Session=Depends(db)):
 f=s.get(StoredFile,fid)
 if not f or not allowed(s,u,f,True):access_denied(s,u,fid)
 return content_response(f,u,s)
@app.get('/files/{fid}/preview')
def preview(fid:int,u=Depends(ready),s:Session=Depends(db)):
 f=s.get(StoredFile,fid)
 if not f or not allowed(s,u,f):access_denied(s,u,fid)
 return content_response(f,u,s,True)

@app.delete('/files/{fid}')
def delete_file(fid:int,u=Depends(ready),s:Session=Depends(db)):
 f=s.get(StoredFile,fid)
 if not f or f.owner_id!=u.id:raise HTTPException(404,'File not found')
 name=f.original_filename;stored=f.stored_filename
 s.query(FileShare).filter_by(file_id=fid).delete();s.query(Announcement).filter_by(file_id=fid).update({'file_id':None});s.delete(f);s.commit();storage.remove(stored);log(s,u.id,'delete',name);return {'message':'File deleted'}
@app.post('/sharing')
def share(x:ShareIn,u=Depends(ready),s:Session=Depends(db)):
 f=s.get(StoredFile,x.file_id)
 if not f or f.owner_id!=u.id:raise HTTPException(403,'You do not own this file')
 if x.permission not in ('view','download'):raise HTTPException(400,'Invalid permission')
 r=s.query(User).filter_by(email=x.recipient_email,is_active=True,approval='approved').first()
 if not r or r.id==u.id:raise HTTPException(400,'Choose another active registered account')
 token=secrets.token_urlsafe(32);expires=now()+dt.timedelta(hours=x.expires_hours)
 existing=s.query(FileShare).filter_by(file_id=f.id,recipient_id=r.id).first()
 if existing:
  existing.is_active=True;existing.permission=x.permission;existing.shared_at=now();existing.expires_at=expires;existing.token_hash=digest(token);existing.reminded=False
 else:s.add(FileShare(file_id=f.id,owner_id=u.id,recipient_id=r.id,permission=x.permission,expires_at=expires,token_hash=digest(token)))
 notify(s,r.id,'share',f'{u.email} shared {f.original_filename} with you. Expires in {x.expires_hours} hours.')
 log(s,u.id,'share',f'{f.original_filename} to {r.email} ({x.permission})')
 return {'message':'File shared','token':token,'expires_at':expires.isoformat()}
@app.post('/sharing/external')
def share_external(x:ExternalShareIn,u=Depends(ready),s:Session=Depends(db)):
 f=s.get(StoredFile,x.file_id)
 if not f or f.owner_id!=u.id:raise HTTPException(403,'You do not own this file')
 if x.permission not in ('view','download'):raise HTTPException(400,'Invalid permission')
 token=secrets.token_urlsafe(32);expires=now()+dt.timedelta(hours=x.expires_hours)
 sh=FileShare(file_id=f.id,owner_id=u.id,recipient_id=None,external_email=None,permission=x.permission,expires_at=expires,token_hash=digest(token))
 s.add(sh);s.commit();s.refresh(sh);log(s,u.id,'external_share',f'{f.original_filename} ({x.permission})')
 return {'message':'External link created','token':token,'expires_at':expires.isoformat(),'share_id':sh.id}
def external_share_for_token(token,s):
 sh=valid_shares(s).filter_by(token_hash=digest(token),recipient_id=None).first()
 owner=s.get(User,sh.owner_id) if sh else None
 if not sh or not owner or not owner.is_active:raise HTTPException(403,'Link expired, revoked or invalid')
 return sh
@app.get('/public/shares/{token}')
def public_share(token:str,s:Session=Depends(db)):
 sh=external_share_for_token(token,s)
 f=s.get(StoredFile,sh.file_id)
 if not f:raise HTTPException(404,'Shared file no longer exists')
 return {'id':sh.id,'file_id':f.id,'filename':f.original_filename,'file_size':f.file_size,'permission':sh.permission,'expires_at':sh.expires_at.isoformat(),'owner_name':s.get(User,sh.owner_id).full_name}
@app.get('/public/shares/{token}/preview')
def public_preview(token:str,s:Session=Depends(db)):
 sh=external_share_for_token(token,s)
 f=s.get(StoredFile,sh.file_id)
 if not f:raise HTTPException(404,'Shared file no longer exists')
 return content_response(f,ExternalActor(),s,True)
@app.get('/public/shares/{token}/download')
def public_download(token:str,s:Session=Depends(db)):
 sh=external_share_for_token(token,s)
 if sh.permission!='download':raise HTTPException(403,'This link is view-only')
 f=s.get(StoredFile,sh.file_id)
 if not f:raise HTTPException(404,'Shared file no longer exists')
 return content_response(f,ExternalActor(),s)
@app.get('/sharing/link/{token}')
def open_link(token:str,u=Depends(ready),s:Session=Depends(db)):
 sh=valid_shares(s).filter_by(token_hash=digest(token),recipient_id=u.id).first()
 if not sh or not s.get(User,sh.owner_id).is_active:raise HTTPException(403,'Link expired, revoked or not intended for this account')
 log(s,u.id,'open_link',f'Share #{sh.id}')
 return shareout(sh,s)

def shareout(sh,s):
 f=s.get(StoredFile,sh.file_id);r=s.get(User,sh.recipient_id) if sh.recipient_id else None;o=s.get(User,sh.owner_id)
 return dict(id=sh.id,file_id=sh.file_id,filename=f.original_filename if f else 'Deleted file',file_size=f.file_size if f else 0,recipient_name=r.full_name if r else 'External user',recipient_email=r.email if r else (sh.external_email or 'Anyone with link'),external=sh.recipient_id is None,owner_name=o.full_name if o else '',owner_email=o.email if o else '',permission=sh.permission,shared_at=sh.shared_at.isoformat(),expires_at=sh.expires_at.isoformat(),is_active=bool(sh.is_active and sh.expires_at>now()))
@app.get('/sharing/received')
def received(u=Depends(ready),s:Session=Depends(db)):return [shareout(x,s) for x in valid_shares(s).filter_by(recipient_id=u.id).order_by(FileShare.shared_at.desc()).all()]
@app.get('/sharing/sent')
def sent(u=Depends(ready),s:Session=Depends(db)):return [shareout(x,s) for x in valid_shares(s).filter_by(owner_id=u.id).order_by(FileShare.shared_at.desc()).all()]
@app.delete('/sharing/{sid}')
def revoke(sid:int,u=Depends(ready),s:Session=Depends(db)):
 sh=s.get(FileShare,sid)
 if not sh or sh.owner_id!=u.id:raise HTTPException(404,'Share not found')
 sh.is_active=False;notify(s,sh.recipient_id,'revoke','Access to a shared file was revoked.');s.commit();log(s,u.id,'revoke',f'Share {sid}');return {'message':'Access revoked'}
@app.get('/activity')
def activity(u=Depends(ready),s:Session=Depends(db)):return [activityout(x,s) for x in s.query(ActivityLog).filter_by(user_id=u.id).order_by(ActivityLog.timestamp.desc()).limit(100).all()]
@app.get('/dashboard')
def dashboard(u=Depends(ready),s:Session=Depends(db)):
 return {'total_files':s.query(StoredFile).filter_by(owner_id=u.id).count(),'shared_by_me':valid_shares(s).filter_by(owner_id=u.id).count(),'shared_with_me':valid_shares(s).filter_by(recipient_id=u.id).count(),'recent_files':[fileout(f,s) for f in s.query(StoredFile).filter_by(owner_id=u.id).order_by(StoredFile.uploaded_at.desc()).limit(5)],'recent_activities':[activityout(a,s) for a in s.query(ActivityLog).filter_by(user_id=u.id).order_by(ActivityLog.timestamp.desc()).limit(6)]}
@app.get('/admin/dashboard')
def admin_dashboard(u=Depends(admin),s:Session=Depends(db)):
 return {'users':s.query(User).count(),'active_users':s.query(User).filter_by(is_active=True).count(),'inactive_users':s.query(User).filter_by(is_active=False).count(),'files':s.query(StoredFile).count(),'shares':valid_shares(s).count(),'recent_activities':[activityout(a,s) for a in s.query(ActivityLog).order_by(ActivityLog.timestamp.desc()).limit(10)]}
@app.get('/admin/users')
def admin_users(u=Depends(admin),s:Session=Depends(db)):return [userout(x) for x in s.query(User).order_by(User.created_at.desc())]
def last_admin(s,target):return target.role=='admin' and target.is_active and s.query(User).filter_by(role='admin',is_active=True).count()<=1
@app.patch('/admin/users/{uid}/status')
def status(uid:int,x:StatusIn,u=Depends(admin),s:Session=Depends(db)):
 target=s.get(User,uid)
 if not target:raise HTTPException(404,'User not found')
 if target.role=='organization' and target.approval!='approved':raise HTTPException(400,'Use Organization Approvals')
 if not x.is_active and last_admin(s,target):raise HTTPException(400,'Cannot deactivate the last active administrator')
 target.is_active=x.is_active
 if not x.is_active:s.query(AuthSession).filter_by(user_id=uid).update({'revoked':True})
 s.commit();log(s,u.id,'admin_status',f'{target.email}: {x.is_active}');return userout(target)
@app.patch('/admin/users/{uid}/role')
def role(uid:int,x:RoleIn,u=Depends(admin),s:Session=Depends(db)):
 target=s.get(User,uid)
 if not target:raise HTTPException(404,'User not found')
 if target.oidc_subject and x.role=='admin':raise HTTPException(400,'An external sign-in account cannot become a system administrator')
 if target.role=='organization':raise HTTPException(400,'Organization accounts cannot be converted to another role')
 if x.role not in ('user','admin'):raise HTTPException(400,'Invalid role')
 if x.role!='admin' and last_admin(s,target):raise HTTPException(400,'Cannot demote last active administrator')
 target.role=x.role;s.query(AuthSession).filter_by(user_id=uid).update({'revoked':True});s.commit();log(s,u.id,'admin_role',f'{target.email}: {x.role}');return userout(target)
@app.get('/admin/files')
def admin_files(u=Depends(admin),s:Session=Depends(db)):return [fileout(x,s) for x in s.query(StoredFile).order_by(StoredFile.uploaded_at.desc()).all()]
@app.get('/admin/shares')
def admin_shares(u=Depends(admin),s:Session=Depends(db)):return [shareout(x,s) for x in valid_shares(s).order_by(FileShare.shared_at.desc()).all()]
@app.get('/admin/activity')
def admin_activity(u=Depends(admin),s:Session=Depends(db)):return [activityout(x,s) for x in s.query(ActivityLog).order_by(ActivityLog.timestamp.desc()).limit(500).all()]
@app.get('/admin/security')
def security(u=Depends(admin),s:Session=Depends(db)):
 return {'failed_logins':s.query(ActivityLog).filter_by(action='failed_login').count(),'recent_logins':[activityout(x,s) for x in s.query(ActivityLog).filter(ActivityLog.action.in_(['login','failed_login'])).order_by(ActivityLog.timestamp.desc()).limit(30)],'security_events':[activityout(x,s) for x in s.query(ActivityLog).filter(ActivityLog.action.in_(['failed_login','admin_status','admin_role','password_change','revoke','unauthorized_access','rotate_keys','mfa_enabled','mfa_disabled','password_reset','organization_approval'])).order_by(ActivityLog.timestamp.desc()).limit(30)]}

# Milestone 3: monitoring, notifications, reporting, analytics and anomaly detection.
class ReadNotification(BaseModel):
 is_read:bool=True
@app.get('/notifications')
def notifications(u=Depends(ready),s:Session=Depends(db)):
 return [notificationout(n) for n in s.query(Notification).filter_by(user_id=u.id).order_by(Notification.created_at.desc()).limit(100)]
@app.patch('/notifications/{nid}')
def read_notification(nid:int,x:ReadNotification,u=Depends(ready),s:Session=Depends(db)):
 n=s.get(Notification,nid)
 if not n or n.user_id!=u.id:raise HTTPException(404,'Notification not found')
 n.is_read=x.is_read;s.commit();return notificationout(n)
@app.post('/notifications/read-all')
def read_all_notifications(u=Depends(ready),s:Session=Depends(db)):
 count=s.query(Notification).filter_by(user_id=u.id,is_read=False).update({'is_read':True});s.commit();return {'updated':count}
@app.get('/security/alerts')
def my_alerts(u=Depends(ready),s:Session=Depends(db)):
 return [alertout(a) for a in s.query(SecurityAlert).filter_by(user_id=u.id).order_by(SecurityAlert.created_at.desc()).limit(100)]
@app.get('/admin/alerts')
def all_alerts(u=Depends(admin),s:Session=Depends(db)):
 return [alertout(a) for a in s.query(SecurityAlert).order_by(SecurityAlert.created_at.desc()).limit(200)]
@app.get('/analytics')
def analytics(u=Depends(ready),s:Session=Depends(db)):
 files=s.query(StoredFile).filter_by(owner_id=u.id).all()
 events=s.query(ActivityLog).filter_by(user_id=u.id).all()
 active_shares=valid_shares(s).filter_by(owner_id=u.id).count()
 by_type=collections.Counter((f.file_type or 'other').lower() for f in files)
 cutoff=now()-dt.timedelta(days=6)
 daily=collections.Counter((a.timestamp.date().isoformat(),a.action) for a in events if a.timestamp>=cutoff)
 timeline=[{'day':(now().date()-dt.timedelta(days=6-i)).isoformat(),'uploads':daily[((now().date()-dt.timedelta(days=6-i)).isoformat(),'upload')],'downloads':daily[((now().date()-dt.timedelta(days=6-i)).isoformat(),'download')]} for i in range(7)]
 return {'file_count':len(files),'storage_bytes':sum(f.file_size or 0 for f in files),'uploads':sum(a.action=='upload' for a in events),'downloads':sum(a.action=='download' for a in events),'shares':active_shares,'file_types':[{'name':k,'count':v} for k,v in sorted(by_type.items())],'daily':timeline}
@app.get('/admin/analytics')
def admin_analytics(u=Depends(admin),s:Session=Depends(db)):
 files=s.query(StoredFile).all();events=s.query(ActivityLog).all()
 by_action=collections.Counter(a.action for a in events)
 return {'users':s.query(User).count(),'files':len(files),'storage_bytes':sum(f.file_size or 0 for f in files),'active_shares':valid_shares(s).count(),'failed_logins':by_action['failed_login'],'downloads':by_action['download'],'uploads':by_action['upload'],'action_counts':[{'name':k,'count':v} for k,v in sorted(by_action.items())],'alerts':s.query(SecurityAlert).count()}
@app.get('/reports/activity')
def activity_report(u=Depends(ready),s:Session=Depends(db)):
 events=s.query(ActivityLog).filter_by(user_id=u.id).order_by(ActivityLog.timestamp.desc()).limit(1000).all()
 return {'total':len(events),'events':[activityout(a,s) for a in events]}
@app.get('/admin/reports/activity')
def admin_activity_report(u=Depends(admin),s:Session=Depends(db)):
 events=s.query(ActivityLog).order_by(ActivityLog.timestamp.desc()).limit(2000).all()
 return {'total':len(events),'events':[activityout(a,s) for a in events]}

# Organization accounts and membership: managers cannot inspect members' private files.
def org_user(u=Depends(ready)):
 if u.role!='organization':raise HTTPException(403,'Organization account required')
 return u

class ApprovalIn(BaseModel):
 approve:bool
class MemberIn(EmailModel):
 email:str
class InviteIn(BaseModel):
 accept:bool
class AnnounceIn(BaseModel):
 title:str=Field(min_length=2,max_length=150)
 message:str=Field(min_length=2,max_length=2000)
 priority:str='normal'
 file_id:Optional[int]=None
 permission:str='view'

@app.get('/admin/organizations')
def organizations(u=Depends(admin),s:Session=Depends(db)):
 return [userout(x) for x in s.query(User).filter_by(role='organization').order_by(User.created_at.desc())]

@app.patch('/admin/organizations/{uid}')
def approve_org(uid:int,x:ApprovalIn,u=Depends(admin),s:Session=Depends(db)):
 org=s.get(User,uid)
 if not org or org.role!='organization' or org.approval!='pending':raise HTTPException(404,'Pending request not found')
 org.approval='approved' if x.approve else 'rejected';org.is_active=x.approve
 notify(s,uid,'organization_approval','Organization approved.' if x.approve else 'Organization request rejected.')
 log(s,u.id,'organization_approval',f'{org.organization_name}: {org.approval}')
 return userout(org)

def memberout(m,s):
 member=s.get(User,m.user_id);org=s.get(User,m.org_id)
 return dict(id=m.id,org_id=m.org_id,organization_name=org.organization_name,user_id=m.user_id,email=member.email,full_name=member.full_name,status=m.status)

@app.get('/organization/members')
def members(u=Depends(org_user),s:Session=Depends(db)):
 return [memberout(m,s) for m in s.query(Membership).filter_by(org_id=u.id).order_by(Membership.created_at.desc())]

@app.post('/organization/members')
def invite(x:MemberIn,u=Depends(org_user),s:Session=Depends(db)):
 r=s.query(User).filter_by(email=x.email,role='user',is_active=True).first()
 if not r:raise HTTPException(404,'Active regular user not found')
 m=s.query(Membership).filter_by(org_id=u.id,user_id=r.id).first()
 if m and m.status in ('pending','active'):raise HTTPException(409,'Invitation already pending or user is a member')
 if m:m.status='pending'
 else:s.add(Membership(org_id=u.id,user_id=r.id))
 notify(s,r.id,'invite',f'{u.organization_name} invited you to join. Open Organizations to respond.')
 log(s,u.id,'invite_member',r.email)
 return {'message':'Invitation sent'}

@app.delete('/organization/members/{mid}')
def remove_member(mid:int,u=Depends(org_user),s:Session=Depends(db)):
 m=s.get(Membership,mid)
 if not m or m.org_id!=u.id:raise HTTPException(404,'Membership not found')
 m.status='removed';notify(s,m.user_id,'membership','Organization membership was removed.')
 log(s,u.id,'remove_member',str(mid));return {'message':'Membership removed'}

@app.get('/organizations/mine')
def my_orgs(u=Depends(ready),s:Session=Depends(db)):
 return [memberout(m,s) for m in s.query(Membership).filter(Membership.user_id==u.id,Membership.status.in_(['active','pending'])).all() if s.get(User,m.org_id).is_active]

@app.patch('/organizations/mine/{mid}')
def accept_invite(mid:int,x:InviteIn,u=Depends(ready),s:Session=Depends(db)):
 m=s.get(Membership,mid)
 if not m or m.user_id!=u.id or m.status!='pending' or not s.get(User,m.org_id).is_active:raise HTTPException(404,'Invitation not found')
 m.status='active' if x.accept else 'declined'
 notify(s,m.org_id,'membership',f'{u.email} {m.status} the invitation.')
 log(s,u.id,'membership_'+m.status,str(mid));return memberout(m,s)

def announcementout(a,s):
 o=s.get(User,a.org_id);f=s.get(StoredFile,a.file_id) if a.file_id else None
 return dict(id=a.id,organization_name=o.organization_name,title=a.title,message=a.message,priority=a.priority,file_id=a.file_id,filename=f.original_filename if f else None,permission=a.permission,created_at=a.created_at.isoformat())

def ordered_announcements(items):
 return sorted(items,key=lambda a:({'urgent':2,'important':1,'normal':0}[a.priority],a.created_at),reverse=True)

@app.get('/organization/announcements')
def org_announcements(u=Depends(org_user),s:Session=Depends(db)):
 return [announcementout(a,s) for a in ordered_announcements(s.query(Announcement).filter_by(org_id=u.id).all())]

@app.post('/organization/announcements')
def publish(x:AnnounceIn,u=Depends(org_user),s:Session=Depends(db)):
 if x.priority not in ('normal','important','urgent') or x.permission not in ('view','download'):raise HTTPException(400,'Invalid priority or permission')
 if x.file_id:
  f=s.get(StoredFile,x.file_id)
  if not f or f.owner_id!=u.id:raise HTTPException(403,'Attachment must belong to your organization')
 a=Announcement(org_id=u.id,title=x.title,message=x.message,priority=x.priority,file_id=x.file_id,permission=x.permission)
 s.add(a)
 for m in s.query(Membership).filter_by(org_id=u.id,status='active'):
  notify(s,m.user_id,'announcement',f'[{x.priority.upper()}] {u.organization_name}: {x.title}')
 log(s,u.id,'publish_announcement',x.title)
 s.refresh(a);return announcementout(a,s)

@app.delete('/organization/announcements/{aid}')
def delete_announcement(aid:int,u=Depends(org_user),s:Session=Depends(db)):
 a=s.get(Announcement,aid)
 if not a or a.org_id!=u.id:raise HTTPException(404,'Announcement not found')
 s.delete(a);log(s,u.id,'delete_announcement',str(aid));return {'message':'Removed'}

@app.get('/announcements')
def announcements(u=Depends(ready),s:Session=Depends(db)):
 ids=[m.org_id for m in s.query(Membership).filter_by(user_id=u.id,status='active') if s.get(User,m.org_id).is_active]
 return [announcementout(a,s) for a in ordered_announcements(s.query(Announcement).filter(Announcement.org_id.in_(ids)).all())]

@app.get('/organization/dashboard')
def org_dashboard(u=Depends(org_user),s:Session=Depends(db)):
 data=dashboard(u,s)
 data.update(organization_name=u.organization_name,members=s.query(Membership).filter_by(org_id=u.id,status='active').count(),pending_members=s.query(Membership).filter_by(org_id=u.id,status='pending').count(),announcements=s.query(Announcement).filter_by(org_id=u.id).count())
 return data

def expiry_reminders():
 with SessionLocal() as s:
  for sh in valid_shares(s).filter(FileShare.reminded==False,FileShare.expires_at<=now()+dt.timedelta(hours=1)).all():
   notify(s,sh.recipient_id,'expiration','A shared file expires within one hour.')
   sh.reminded=True
  s.commit()

@app.get('/admin/storage')
def storage_info(u=Depends(admin)):
 r=storage.ring()
 return {'storage':storage.backend(),'encryption':'AES-256-GCM','key_version':r['active'],'database':'SQLite' if DATABASE_URL.startswith('sqlite') else 'PostgreSQL','mongo_configured':bool(os.getenv('MONGO_URL')),'redis_configured':bool(os.getenv('REDIS_URL')),'smtp_configured':integrations.email_enabled()}

@app.post('/admin/keys/rotate')
def rotate_keys(u=Depends(admin),s:Session=Depends(db)):
 r=storage.rotate_master_key()
 for f in s.query(StoredFile):
  f.wrapped_key=storage.wrap_key(storage.unwrap_key(f.wrapped_key),r)
 # Old keys are retained for encrypted MFA secrets and recovery/backups.
 log(s,u.id,'rotate_keys',f'Active key version {r["active"]}')
 return {'key_version':r['active']}

# MFA and recovery. The recovery code is displayed once and stored as a digest.
def verify_otp(u,code):
 if not code or not code.isdigit() or len(code)!=6:return False
 secret=storage.unwrap_key(u.mfa_secret).decode()
 t=int(dt.datetime.now(dt.timezone.utc).timestamp())//30
 otp=pyotp.TOTP(secret)
 for step in (t-1,t,t+1):
  if step>(u.mfa_last_step or 0) and secrets.compare_digest(otp.at(step*30),code):
   u.mfa_last_step=step;return True
 return False

class OTPIn(BaseModel):
 code:str
class RecoveryIn(BaseModel):
 password:str
class ResetIn(EmailModel):
 email:str
 code:str
 new_password:str=Field(min_length=8,max_length=128)
class ResetRequest(EmailModel):
 email:str

@app.post('/auth/mfa/setup')
def mfa_setup(u=Depends(ready),s:Session=Depends(db)):
 if u.mfa_secret:raise HTTPException(409,'MFA already enabled')
 secret=pyotp.random_base32();u.pending_mfa=storage.wrap_key(secret.encode());s.commit()
 return {'secret':secret,'uri':pyotp.TOTP(secret).provisioning_uri(name=u.email,issuer_name='TrustShare')}

@app.post('/auth/mfa/enable')
def mfa_enable(x:OTPIn,u=Depends(ready),s:Session=Depends(db)):
 if u.mfa_secret or not u.pending_mfa:raise HTTPException(400,'Start MFA setup first')
 secret=storage.unwrap_key(u.pending_mfa).decode()
 if not pyotp.TOTP(secret).verify(x.code,valid_window=1):raise HTTPException(400,'Invalid authenticator code')
 u.mfa_secret=u.pending_mfa;u.pending_mfa=None;u.mfa_last_step=-1
 log(s,u.id,'mfa_enabled');return {'message':'MFA enabled'}

@app.post('/auth/mfa/disable')
def mfa_disable(x:OTPIn,u=Depends(ready),s:Session=Depends(db)):
 if not u.mfa_secret or not verify_otp(u,x.code):raise HTTPException(400,'Invalid or already used authenticator code')
 u.mfa_secret=None;u.pending_mfa=None;log(s,u.id,'mfa_disabled');return {'message':'MFA disabled'}

@app.post('/auth/recovery-code')
def recovery_code(x:RecoveryIn,u=Depends(ready),s:Session=Depends(db)):
 try:ph.verify(u.password_hash,x.password)
 except (VerifyMismatchError,VerificationError):raise HTTPException(400,'Incorrect password')
 code=secrets.token_urlsafe(24);u.recovery_hash=digest(code)
 log(s,u.id,'recovery_code_created');return {'code':code}

@app.post('/auth/reset-request')
def reset_request(x:ResetRequest,s:Session=Depends(db)):
 u=s.query(User).filter_by(email=x.email,is_active=True).first()
 if u and integrations.email_enabled():
  code=secrets.token_urlsafe(32)
  s.query(ResetToken).filter_by(user_id=u.id,used=False).update({'used':True})
  s.add(ResetToken(user_id=u.id,token_hash=digest(code),expires_at=now()+dt.timedelta(minutes=20)));s.commit()
  integrations.mail(u.email,'TrustShare password reset','Enter this one-time reset code within 20 minutes: '+code)
 return {'message':'If the account exists and email is configured, a reset code was sent. You can also use your saved recovery code.'}

@app.post('/auth/reset-password')
def reset_password(x:ResetIn,s:Session=Depends(db)):
 u=s.query(User).filter_by(email=x.email,is_active=True).first()
 if not u:raise HTTPException(400,'Invalid or expired recovery code')
 code_hash=digest(x.code)
 email_token=s.query(ResetToken).filter(ResetToken.user_id==u.id,ResetToken.token_hash==code_hash,ResetToken.used==False,ResetToken.expires_at>now()).first()
 if u.recovery_hash and secrets.compare_digest(u.recovery_hash,code_hash):u.recovery_hash=None
 elif email_token:email_token.used=True
 else:raise HTTPException(400,'Invalid or expired recovery code')
 u.password_hash=ph.hash(x.new_password);u.must_change_password=False
 s.query(AuthSession).filter_by(user_id=u.id).update({'revoked':True})
 s.query(ResetToken).filter_by(user_id=u.id).update({'used':True})
 notify(s,u.id,'security','Your password was reset. Existing sessions have been revoked.');log(s,u.id,'password_reset')
 return {'message':'Password reset. Please log in again.'}

@app.get('/health')
def health():return {'status':'ok','storage':storage.backend()}

class FolderIn(BaseModel):
 folder:str=Field(min_length=1,max_length=100)
@app.patch('/files/{fid}/folder')
def move_file(fid:int,x:FolderIn,u=Depends(ready),s:Session=Depends(db)):
 f=s.get(StoredFile,fid)
 if not f or f.owner_id!=u.id:raise HTTPException(404,'File not found')
 f.folder=x.folder.strip() or 'General';log(s,u.id,'move_file',f.original_filename);return fileout(f,s)

@app.get('/auth/options')
def auth_options():return {'oidc_enabled':OIDC_ENABLED,'email_recovery_enabled':integrations.email_enabled()}

@app.get('/auth/oidc/start')
async def oidc_start(request:Request):
 if not OIDC_ENABLED:raise HTTPException(503,'Google sign-in is not configured')
 return await oauth.google.authorize_redirect(request,os.environ['PUBLIC_BASE_URL'].rstrip('/')+'/api/auth/oidc/callback')

@app.get('/auth/oidc/callback')
async def oidc_callback(request:Request,s:Session=Depends(db)):
 if not OIDC_ENABLED:raise HTTPException(503,'Google sign-in is not configured')
 try:
  token=await oauth.google.authorize_access_token(request)
  info=token.get('userinfo') or {}
  if info.get('email_verified') is not True or not info.get('sub') or not info.get('email'):raise ValueError('Verified account required')
 except Exception:
  return RedirectResponse('/login?oidc_error=Verification+failed')
 email=info['email'].lower()
 subject=info['sub']
 u=s.query(User).filter_by(oidc_subject=subject).first()
 if not u:
  if s.query(User).filter_by(email=email).first():return RedirectResponse('/login?oidc_error=Email+already+registered.+Use+password+sign-in.')
  u=User(full_name=(info.get('name') or email)[:150],email=email,password_hash=ph.hash(secrets.token_urlsafe(48)),role='user',oidc_subject=subject)
  s.add(u);s.commit();s.refresh(u);log(s,u.id,'oidc_register')
 if not u.is_active or u.role!='user':return RedirectResponse('/login?oidc_error=Account+unavailable')
 raw=secrets.token_urlsafe(32);s.add(OIDCTicket(id=digest(raw),user_id=u.id,expires_at=now()+dt.timedelta(minutes=2)));s.commit()
 return RedirectResponse('/login?oidc_ticket='+raw)
class OIDCExchange(BaseModel):
 ticket:str
 otp:str=''
@app.post('/auth/oidc/exchange')
def oidc_exchange(x:OIDCExchange,s:Session=Depends(db)):
 if not OIDC_ENABLED:raise HTTPException(503,'Google sign-in is not configured')
 row=s.get(OIDCTicket,digest(x.ticket))
 if not row or row.expires_at<=now():raise HTTPException(401,'Sign-in ticket expired')
 u=s.get(User,row.user_id)
 if not u or not u.is_active or u.role!='user':raise HTTPException(403,'Account unavailable')
 if u.mfa_secret and not verify_otp(u,x.otp):raise HTTPException(401,'Authenticator code required')
 s.delete(row)
 return issue_session(u,s)

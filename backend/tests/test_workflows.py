"""End-to-end API checks. Run with python -m unittest discover -s tests -v."""
import os, tempfile, unittest, datetime as dt, pathlib
from unittest.mock import patch
from fastapi.testclient import TestClient
tmp=tempfile.TemporaryDirectory()
os.environ["DATA_DIR"]=tmp.name
os.environ["JWT_SECRET"]="test-secret-only-"+("x"*50)
os.environ["ADMIN_PASSWORD"]="ChangeMe123!"
for name in ("DATABASE_URL","S3_BUCKET","MONGO_URL","REDIS_URL","SMTP_HOST"):
    os.environ.pop(name,None)
from app import main as m
from app import storage

class Workflows(unittest.TestCase):
    def test_complete(self):
        with TestClient(m.app) as c:
            def check(r,status=200):
                self.assertEqual(r.status_code,status,r.text)
                return r.json()
            def reg(email,role="user"):
                return check(c.post("/auth/register",json={"full_name":"Test Person","email":email,"password":"Password123!","role":role,"organization_name":"Demo College" if role=="organization" else ""}))
            def login(email,role="user",password="Password123!",otp=""):
                return {"Authorization":"Bearer "+check(c.post("/auth/login",json={"email":email,"password":password,"role":role,"otp":otp}))["access_token"]}
            a=login("admin@trustshare.local","admin","ChangeMe123!")
            self.assertEqual(c.get("/admin/users",headers=a).status_code,403)
            check(c.post("/auth/change-password",headers=a,json={"old_password":"ChangeMe123!","new_password":"AdminNew123!"}))
            alice=reg("alice@example.com")
            bob=reg("bob@example.com")
            eve=reg("eve@example.com")
            org=reg("college@example.com","organization")
            self.assertEqual(org["approval"],"pending")
            self.assertEqual(c.post("/auth/login",json={"email":"college@example.com","password":"Password123!"}).status_code,403)
            self.assertEqual(c.post("/auth/register",json={"full_name":"Bad Admin","email":"bad@example.com","password":"Password123!","role":"admin"}).status_code,400)
            ah=login("alice@example.com");bh=login("bob@example.com");eh=login("eve@example.com")
            self.assertEqual(c.get("/admin/organizations",headers=ah).status_code,403)
            check(c.patch(f"/admin/organizations/{org['id']}",headers=a,json={"approve":True}))
            oh=login("college@example.com","organization")
            self.assertEqual(c.get("/admin/users",headers=oh).status_code,403)
            self.assertEqual(c.get("/organization/members",headers=bh).status_code,403)
            check(c.post("/organization/members",headers=oh,json={"email":"bob@example.com"}))
            invite=check(c.get("/organizations/mine",headers=bh))[0]
            check(c.patch(f"/organizations/mine/{invite['id']}",headers=bh,json={"accept":True}))
            plain=b"%PDF-1.4\nprivate demo document\n%%EOF"
            file=check(c.post("/files",headers=ah,files={"file":("notice.pdf",plain,"application/pdf")},data={"folder":"Coursework"}))
            fid=file["id"];self.assertTrue(file["encrypted"]);self.assertEqual(file["folder"],"Coursework")
            stored=list(pathlib.Path(tmp.name,"uploads").glob("*.enc"))
            self.assertEqual(len(stored),1);self.assertNotIn(plain,stored[0].read_bytes());self.assertTrue(stored[0].read_bytes().startswith(b"TSG1"))
            self.assertEqual(c.get(f"/files/{fid}/download",headers=ah).content,plain)
            self.assertEqual(c.get(f"/files/{fid}/download",headers=a).status_code,403)
            for _ in range(3):self.assertEqual(c.get(f"/files/{fid}/preview",headers=eh).status_code,403)
            self.assertTrue(check(c.get("/security/alerts",headers=eh)))
            link=check(c.post("/sharing",headers=ah,json={"file_id":fid,"recipient_email":"bob@example.com","permission":"view","expires_hours":1}))["token"]
            p=c.get(f"/files/{fid}/preview",headers=bh);self.assertEqual(p.content,plain);self.assertEqual(p.headers["content-type"],"application/pdf")
            self.assertEqual(c.get(f"/files/{fid}/download",headers=bh).status_code,403)
            self.assertEqual(c.get("/sharing/link/"+link,headers=eh).status_code,403)
            share=check(c.get("/sharing/link/"+link,headers=bh))
            check(c.delete(f"/sharing/{share['id']}",headers=ah))
            self.assertEqual(c.get("/sharing/link/"+link,headers=bh).status_code,403)
            link2=check(c.post("/sharing",headers=ah,json={"file_id":fid,"recipient_email":"bob@example.com","permission":"download","expires_hours":1}))["token"]
            self.assertEqual(c.get(f"/files/{fid}/download",headers=bh).content,plain)
            with m.SessionLocal() as db:
                sh=db.query(m.FileShare).filter_by(file_id=fid).first();sh.expires_at=m.now()-dt.timedelta(seconds=1);db.commit()
            self.assertEqual(c.get("/sharing/link/"+link2,headers=bh).status_code,403)
            self.assertEqual(c.get(f"/files/{fid}/download",headers=bh).status_code,403)
            ver=check(c.post("/files",headers=ah,files={"file":("notice2.pdf",plain,"application/pdf")},data={"parent_id":fid}))
            self.assertEqual(ver["version"],2)
            f=check(c.post("/files",headers=oh,files={"file":("college.pdf",plain,"application/pdf")}));ofid=f["id"]
            check(c.post("/organization/announcements",headers=oh,json={"title":"Normal notice","message":"Routine news","priority":"normal"}))
            check(c.post("/organization/announcements",headers=oh,json={"title":"Exam timetable","message":"Important message","priority":"urgent","file_id":ofid,"permission":"view"}))
            feed=check(c.get("/announcements",headers=bh));self.assertEqual(feed[0]["priority"],"urgent")
            self.assertEqual(check(c.get("/announcements",headers=eh)),[])
            self.assertEqual(c.get(f"/files/{ofid}/preview",headers=bh).content,plain)
            self.assertEqual(c.get(f"/files/{ofid}/download",headers=bh).status_code,403)
            check(c.delete(f"/organization/members/{invite['id']}",headers=oh))
            self.assertEqual(c.get(f"/files/{ofid}/preview",headers=bh).status_code,403)
            self.assertEqual(check(c.get("/announcements",headers=bh)),[])
            external=check(c.post("/sharing/external",headers=ah,json={"file_id":fid,"permission":"view","expires_hours":1}))
            public=check(c.get("/public/shares/"+external["token"]))
            self.assertEqual(public["filename"],"notice.pdf")
            self.assertEqual(c.get("/public/shares/"+external["token"]+"/preview").content,plain)
            self.assertEqual(c.get("/public/shares/"+external["token"]+"/download").status_code,403)
            check(c.delete(f"/sharing/{external['share_id']}",headers=ah))
            self.assertEqual(c.get("/public/shares/"+external["token"]).status_code,403)
            expiring=check(c.post("/sharing/external",headers=ah,json={"file_id":fid,"permission":"view","expires_hours":1}))
            with m.SessionLocal() as db:
                sh=db.query(m.FileShare).filter_by(token_hash=m.digest(expiring["token"])).first()
                sh.expires_at=m.now()-dt.timedelta(seconds=1);db.commit()
            self.assertEqual(c.get("/public/shares/"+expiring["token"]).status_code,403)
            external2=check(c.post("/sharing/external",headers=ah,json={"file_id":fid,"permission":"download","expires_hours":1}))
            self.assertEqual(c.get("/public/shares/"+external2["token"]+"/download").content,plain)
            check(c.post("/admin/keys/rotate",headers=a))
            self.assertEqual(c.get(f"/files/{fid}/download",headers=ah).content,plain)
            self.assertTrue(check(c.get("/analytics",headers=ah))["storage_bytes"]>0)
            self.assertTrue(check(c.get("/admin/reports/activity",headers=a))["total"]>0)
            self.assertTrue(check(c.get("/notifications",headers=bh)))
            for _ in range(5):
                self.assertEqual(c.post("/auth/login",json={"email":"alice@example.com","password":"wrong"}).status_code,401)
            self.assertTrue(any(x["kind"]=="repeated_failed_login" for x in check(c.get("/admin/alerts",headers=a))))
            recovery=check(c.post("/auth/recovery-code",headers=ah,json={"password":"Password123!"}))["code"]
            check(c.post("/auth/reset-password",json={"email":"alice@example.com","code":recovery,"new_password":"NewPassword123!"}))
            self.assertEqual(c.get("/auth/me",headers=ah).status_code,401)
            ah=login("alice@example.com",password="NewPassword123!")
            secret=check(c.post("/auth/mfa/setup",headers=ah))["secret"]
            import pyotp
            otp=pyotp.TOTP(secret).now()
            check(c.post("/auth/mfa/enable",headers=ah,json={"code":otp}))
            self.assertEqual(c.post("/auth/login",json={"email":"alice@example.com","password":"NewPassword123!"}).status_code,401)
            ah2=login("alice@example.com",password="NewPassword123!",otp=otp)
            self.assertEqual(c.post("/auth/login",json={"email":"alice@example.com","password":"NewPassword123!","otp":otp}).status_code,401)
            check(c.post("/auth/logout",headers=ah2))
            self.assertEqual(c.get("/auth/me",headers=ah2).status_code,401)
            self.assertEqual(c.get("/health").status_code,200)
    def test_s3_adapter_ciphertext(self):
        class FakeS3:
            blobs={}
            def put_object(self, **kw): self.blobs[kw["Key"]]=kw["Body"]
            def get_object(self, **kw):
                import io
                return {"Body":io.BytesIO(self.blobs[kw["Key"]])}
            def delete_object(self, **kw): self.blobs.pop(kw["Key"],None)
        fake=FakeS3()
        with patch.dict(os.environ,{"S3_BUCKET":"test-private-bucket"}),patch.object(storage,"_client",return_value=fake):
            cipher,wrapped=storage.encrypt_bytes(b"cloud test confidential")
            storage.put("test.enc",cipher)
            self.assertNotIn(b"cloud test confidential",fake.blobs["trustshare/test.enc"])
            self.assertEqual(storage.decrypt_bytes(storage.get("test.enc"),wrapped),b"cloud test confidential")
            storage.remove("test.enc")
            self.assertFalse(fake.blobs)
    def test_authenticated_ciphertext(self):
        encrypted,wrapped=storage.encrypt_bytes(b"sample")
        self.assertEqual(storage.decrypt_bytes(encrypted,wrapped),b"sample")
        with self.assertRaises(Exception):storage.decrypt_bytes(encrypted[:-1]+bytes([encrypted[-1]^1]),wrapped)

if __name__=="__main__":unittest.main()

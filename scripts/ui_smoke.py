"""Optional local browser end-to-end smoke test. Requires playwright + Chromium."""
import os,subprocess,time,sys
from pathlib import Path
import httpx
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
port=8765;url=f"http://127.0.0.1:{port}"
env=os.environ.copy();env["OPENBLAS_NUM_THREADS"]="2"
proc=subprocess.Popen([sys.executable,"-m","uvicorn","app:app","--host","127.0.0.1","--port",str(port)],cwd=ROOT,env=env,stdout=subprocess.DEVNULL)
try:
 for _ in range(50):
  try:
   if httpx.get(url+"/api/health",timeout=1,trust_env=False).is_success:break
  except Exception:pass
  time.sleep(.2)
 else:raise RuntimeError("Local server is unavailable")
 with sync_playwright() as p:
  browser=p.chromium.launch(executable_path=os.getenv("CHROMIUM_EXECUTABLE") or None,headless=True,args=["--no-sandbox"])
  page=browser.new_page(viewport={"width":1440,"height":900});errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
  page.goto(url);page.get_by_text("How can we help").wait_for()
  page.get_by_role("button",name="When will my failed UPI payment be reversed?").click()
  page.get_by_text("Verbatim evidence",exact=True).wait_for(timeout=20000)
  assert "T+2 business days" in page.locator("#messages").inner_text()
  assert page.locator(".source-card").count()>0
  page.get_by_role("button",name="Evaluation",exact=True).click()
  page.get_by_text("Retrieval comparison",exact=True).wait_for()
  assert page.locator("#evalStats").inner_text().find("28")>=0
  page.get_by_role("button",name="Knowledge base",exact=True).click()
  page.get_by_text("FinBase Personal Loans Master Policy",exact=False).wait_for()
  assert page.locator(".doc-row").count()==6
  page.get_by_role("button",name="New conversation",exact=False).click()
  page.get_by_text("How can we help").wait_for()
  page.screenshot(path="/tmp/finbase_desktop.png")
  mobile=browser.new_page(viewport={"width":390,"height":844},is_mobile=True,device_scale_factor=1)
  mobile.goto(url);mobile.get_by_text("How can we help").wait_for()
  assert mobile.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
  mobile.screenshot(path="/tmp/finbase_mobile.png")
  assert not errors,errors
  browser.close()
 print("UI smoke test passed: desktop/mobile, answer, sources, evaluation, knowledge base, reset, no JavaScript errors.")
finally:
 proc.terminate()
 proc.wait(timeout=10)

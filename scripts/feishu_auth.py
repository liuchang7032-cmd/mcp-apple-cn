"""
飞书 OAuth 登录，获取 user_access_token
运行后会自动打开浏览器，登录飞书后自动保存 token
"""
import http.server
import threading
import webbrowser
import urllib.parse
import json
import httpx
import os

APP_ID = "cli_a931776240f9dbc6"
APP_SECRET = "6AiLUGa45Io9cleFaum5CceVTnFZu3nP"
REDIRECT_URI = "http://localhost:9999/callback"
TOKEN_FILE = os.path.join(os.path.dirname(__file__), "feishu_token.json")

auth_code = None


class CallbackHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        global auth_code
        parsed = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(parsed.query)
        if "code" in params:
            auth_code = params["code"][0]
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write("<h2>授权成功，可以关闭此页面</h2>".encode("utf-8"))
        else:
            self.send_response(400)
            self.end_headers()

    def log_message(self, format, *args):
        pass  # 静默日志


def get_app_access_token():
    resp = httpx.post(
        "https://open.feishu.cn/open-apis/auth/v3/app_access_token/internal",
        json={"app_id": APP_ID, "app_secret": APP_SECRET},
    )
    data = resp.json()
    if data.get("code") != 0:
        raise RuntimeError(f"获取 app_access_token 失败: {data}")
    return data["app_access_token"]


def exchange_code_for_token(code, app_access_token):
    resp = httpx.post(
        "https://open.feishu.cn/open-apis/authen/v1/oidc/access_token",
        headers={"Authorization": f"Bearer {app_access_token}"},
        json={"grant_type": "authorization_code", "code": code},
    )
    data = resp.json()
    if data.get("code") != 0:
        raise RuntimeError(f"获取 user_access_token 失败: {data}")
    return data["data"]


def main():
    # 启动本地回调服务器
    server = http.server.HTTPServer(("localhost", 9999), CallbackHandler)
    t = threading.Thread(target=server.handle_request)
    t.start()

    # 打开授权页面
    auth_url = (
        f"https://open.feishu.cn/open-apis/authen/v1/authorize"
        f"?app_id={APP_ID}&redirect_uri={urllib.parse.quote(REDIRECT_URI)}"
        f"&scope=im:message im:chat:readonly im:message.send_as_user&response_type=code"
    )
    print(f"正在打开浏览器进行授权...")
    webbrowser.open(auth_url)

    t.join()
    server.server_close()

    if not auth_code:
        print("未获取到授权码，退出")
        return

    print("获取到授权码，正在换取 user_access_token...")
    app_token = get_app_access_token()
    token_data = exchange_code_for_token(auth_code, app_token)

    with open(TOKEN_FILE, "w", encoding="utf-8") as f:
        json.dump(token_data, f, ensure_ascii=False, indent=2)

    print(f"成功！token 已保存到 {TOKEN_FILE}")
    print(f"user_access_token: {token_data['access_token'][:20]}...")


if __name__ == "__main__":
    main()

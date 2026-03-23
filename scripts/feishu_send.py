"""
以用户身份向飞书群发消息
用法: python feishu_send.py "消息内容" [chat_id]
"""
import sys
import json
import os
import httpx

TOKEN_FILE = os.path.join(os.path.dirname(__file__), "feishu_token.json")


def load_token():
    with open(TOKEN_FILE, encoding="utf-8") as f:
        return json.load(f)["access_token"]


def list_chats(token):
    resp = httpx.get(
        "https://open.feishu.cn/open-apis/im/v1/chats",
        headers={"Authorization": f"Bearer {token}"},
        params={"page_size": 50},
        timeout=30,
        trust_env=False,
    )
    data = resp.json()
    if data.get("code") != 0:
        raise RuntimeError(f"获取群列表失败: {data}")
    return data["data"]["items"]


def send_message(token, chat_id, text):
    resp = httpx.post(
        "https://open.feishu.cn/open-apis/im/v1/messages",
        headers={"Authorization": f"Bearer {token}"},
        params={"receive_id_type": "chat_id"},
        json={
            "receive_id": chat_id,
            "msg_type": "text",
            "content": json.dumps({"text": text}),
        },
        timeout=30,
        trust_env=False,
    )
    data = resp.json()
    if data.get("code") != 0:
        raise RuntimeError(f"发送失败: {data}")
    return data


def main():
    token = load_token()

    if len(sys.argv) < 2:
        print("用法: python feishu_send.py \"消息内容\" [chat_id]")
        print("\n获取群列表中...")
        chats = list_chats(token)
        for c in chats:
            print(f"  {c['chat_id']}  {c.get('name', '(无名称)')}")
        return

    text = sys.argv[1]
    chat_id = sys.argv[2] if len(sys.argv) > 2 else None

    if not chat_id:
        chats = list_chats(token)
        if not chats:
            print("未找到任何群")
            return
        # 自动选第一个群
        chat_id = chats[0]["chat_id"]
        print(f"自动选择群: {chats[0].get('name')} ({chat_id})")

    result = send_message(token, chat_id, text)
    print(f"发送成功: message_id={result['data']['message_id']}")


if __name__ == "__main__":
    main()

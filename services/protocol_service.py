from __future__ import annotations

import base64
import copy
import hashlib
import json
import re
import uuid
from dataclasses import dataclass
from typing import Any, Callable
from urllib.parse import urlencode

import cv2
import numpy as np
import requests
from Crypto.Cipher import AES, PKCS1_v1_5
from Crypto.PublicKey import RSA
from Crypto.Util.Padding import pad


MINIAPP_BASE_URL = "https://snt.snszyl.com"
H5_BASE_URL = "https://snszyl.com"
MINIAPP_APP_ID = "259933"
H5_REQUEST_APP_ID = "9655"
H5_SDK_CLIENT_VERSION = "1.1"
H5_SDK_CLIENT_AGENT_TYPE = "webh5"
H5_X_HAWK_CLIENT = (
    "eyJzZXJpYWwiOiIwMDAwMDAwMDAwMDAwMDAwMDAwIiwib3MiOnsidmVyc2lvbiI6IjQuMCIs"
    "InR5cGUiOiJpUGhvbmUgNSJ9LCJhcHAiOnsidmVyc2lvbiI6IjEuMCJ9fQ=="
)
H5_RSA_PUBLIC_KEY = """-----BEGIN PUBLIC KEY-----
MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEAofUvdZDIAXQloJFPdY6Tcd9u8P/q7r38
yDn5pjYgRK3P9EQ/Dkv8qG98djMYIpBJRvrIX+Jr0lxzrBDtOHXUaEeQnMqGLCMfh2ibR+oeTY4j
teFS2RKGMX1Z2qHbuqJIiETQ/XPIu533q4K9Juz0F2J5prnOkLAGAAOCLU10bgMVFHiyZPtGdOkS
xCNqYzxHtEawjMXsIolgAGYfFcXQkPg6/hC7pbEpsRfugI41GDwlxTROTJL2GLf41nIdjCSLNi93
Xzq8zCY7NG5kzrnrmerKIb9HPuAheq4amvoP5t+JDvKRG9g/AlKys/X0mKtpOL004hv9+VAdvgakD
fZg9wIDAQAB
-----END PUBLIC KEY-----"""


@dataclass(slots=True)
class LoginResult:
    phone: str
    success: bool
    token: str
    login_status: str
    action_status: str
    message: str
    raw: dict[str, Any]


class ProtocolService:
    def __init__(
        self,
        proxy: str | None = None,
        request_logger: Callable[[str, dict[str, Any]], None] | None = None,
    ) -> None:
        self.session = requests.Session()
        self.session.trust_env = False
        self.timeout = 20
        self.request_logger = request_logger
        self._trace: dict[str, Any] = {}
        if proxy:
            proxy_url = proxy if "://" in proxy else f"http://{proxy}"
            self.session.proxies.update({"http": proxy_url, "https": proxy_url})

    def password_login(self, phone: str, password: str) -> LoginResult:
        self._trace = {}
        captcha, login = self._password_login_once(phone, password)
        if self._is_captcha_expired(login):
            self._trace = {}
            captcha, login = self._password_login_once(phone, password)

        if login.get("status") != "0x0000":
            message = login.get("message", "登录失败")
            return LoginResult(
                phone=phone,
                success=False,
                token="",
                login_status="登录失败",
                action_status=message,
                message=message,
                raw=copy.deepcopy(self._trace),
            )

        portal_jwt = str(login.get("jwtToken", ""))
        life_token = ""
        action_status = "登录成功"
        if portal_jwt:
            try:
                exchange = self.exchange_portal_jwt_to_life_access_token(portal_jwt)
                life_token = str(exchange.get("lifeAccessToken", ""))
                if life_token:
                    action_status = "life token 已获取"
            except Exception as exc:
                action_status = f"登录成功，life token 获取失败: {exc}"

        return LoginResult(
            phone=phone,
            success=True,
            token=life_token or portal_jwt,
            login_status="已登录",
            action_status=action_status,
            message=action_status,
            raw=copy.deepcopy(self._trace),
        )

    def _password_login_once(self, phone: str, password: str) -> tuple[dict[str, Any], dict[str, Any]]:
        captcha = self.solve_and_verify_captcha()
        login = self.h5_person_password_login(phone, password, captcha["captchaVerification"])
        return captcha, login

    @staticmethod
    def _is_captcha_expired(login_payload: dict[str, Any]) -> bool:
        return "验证码已失效" in str(login_payload.get("message", ""))

    def _record(self, name: str, payload: dict[str, Any]) -> None:
        safe_payload = copy.deepcopy(payload)
        self._trace[name] = safe_payload
        if self.request_logger is not None:
            self.request_logger(name, safe_payload)

    def miniapp_headers(self, access_token: str = "") -> dict[str, str]:
        return {
            "scca-token-id": access_token,
            "Content-Type": "application/json",
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/132.0.0.0 Safari/537.36 "
                "MicroMessenger/7.0.20.1781(0x6700143B) NetType/WIFI "
                "MiniProgramEnv/Windows WindowsWechat/WMPF WindowsWechat(0x63090a13) "
                "UnifiedPCWindowsWechat(0xf2541868) XWEB/19459"
            ),
            "xweb_xhr": "1",
            "Accept": "*/*",
            "Referer": "https://servicewechat.com/wxdfcd825287355118/55/page-frame.html",
        }

    def h5_headers(self, jwt_token: str = "", extra: dict[str, str] | None = None) -> dict[str, str]:
        headers = {
            "jwtToken": jwt_token,
            "Content-Type": "application/x-www-form-urlencoded",
            "AppID": H5_REQUEST_APP_ID,
            "sdkClientAgentType": H5_SDK_CLIENT_AGENT_TYPE,
            "X-Hawk-Client": H5_X_HAWK_CLIENT,
            "sdkClientVersion": H5_SDK_CLIENT_VERSION,
            "userlocation": "",
        }
        if extra:
            headers.update(extra)
        return headers

    @staticmethod
    def rsa_encrypt(plain_text: str) -> str:
        cipher = PKCS1_v1_5.new(RSA.import_key(H5_RSA_PUBLIC_KEY))
        return base64.b64encode(cipher.encrypt(plain_text.encode("utf-8"))).decode("ascii")

    @staticmethod
    def aes_encrypt_ecb_pkcs7(plain_text: str, key: str) -> str:
        cipher = AES.new(key.encode("utf-8"), AES.MODE_ECB)
        encrypted = cipher.encrypt(pad(plain_text.encode("utf-8"), AES.block_size))
        return base64.b64encode(encrypted).decode("ascii")

    @staticmethod
    def password_sha1_base64(password: str) -> str:
        return base64.b64encode(hashlib.sha1(password.encode("utf-8")).digest()).decode("ascii")

    def encrypt_h5_form(self, form: dict[str, Any]) -> dict[str, str]:
        return {key: self.rsa_encrypt("" if value is None else str(value)) for key, value in form.items()}

    def h5_user_logon(self, username: str, password: str, captcha_verify: str = "") -> dict[str, Any]:
        response = self.session.post(
            f"{H5_BASE_URL}/services/rest/scca/app/userLogon",
            data=urlencode(
                self.encrypt_h5_form(
                    {
                        "username": username,
                        "password": password,
                        "captchaVerify": captcha_verify,
                    }
                )
            ),
            headers=self.h5_headers(extra={"enc_method": "v1"}),
            timeout=self.timeout,
        )
        data = response.json()
        self._record("userLogon", data)
        return data

    def h5_person_password_login(self, username: str, password: str, captcha_verification: str) -> dict[str, Any]:
        captcha_verify = json.dumps({"captchaVerification": captcha_verification}, separators=(",", ":"))
        return self.h5_user_logon(username, self.password_sha1_base64(password), captcha_verify)

    def captcha_get(self) -> dict[str, Any]:
        client_uid = f"slider-{uuid.uuid4()}"
        response = self.session.post(
            f"{H5_BASE_URL}/captcha-api/captcha/get",
            json={"captchaType": "blockPuzzle", "clientUid": client_uid, "ts": self._timestamp_ms()},
            timeout=self.timeout,
        )
        data = response.json()
        data["_client_uid"] = client_uid
        return data

    def captcha_check(self, token: str, secret_key: str, x: float, client_uid: str, y: float = 5.0) -> dict[str, Any]:
        point_json = json.dumps({"x": x, "y": y}, separators=(",", ":"))
        response = self.session.post(
            f"{H5_BASE_URL}/captcha-api/captcha/check",
            json={
                "captchaType": "blockPuzzle",
                "pointJson": self.aes_encrypt_ecb_pkcs7(point_json, secret_key),
                "token": token,
                "clientUid": client_uid,
                "ts": self._timestamp_ms(),
            },
            timeout=self.timeout,
        )
        data = response.json()
        data["_captchaVerification"] = self.aes_encrypt_ecb_pkcs7(f"{token}---{point_json}", secret_key)
        self._record("captcha/check", data)
        return data

    def solve_and_verify_captcha(self) -> dict[str, Any]:
        captcha = self.captcha_get()
        rep_data = captcha["repData"]
        solved = self.solve_block_puzzle_x(rep_data["originalImageBase64"], rep_data["jigsawImageBase64"])
        checked = self.captcha_check(rep_data["token"], rep_data["secretKey"], solved["x"], captcha["_client_uid"])
        return {
            "captcha_get": captcha,
            "solved": solved,
            "captcha_check": checked,
            "captchaVerification": checked["_captchaVerification"],
        }

    @staticmethod
    def solve_block_puzzle_x(original_b64: str, jigsaw_b64: str) -> dict[str, Any]:
        bg = cv2.imdecode(np.frombuffer(base64.b64decode(original_b64), np.uint8), cv2.IMREAD_UNCHANGED)
        piece = cv2.imdecode(np.frombuffer(base64.b64decode(jigsaw_b64), np.uint8), cv2.IMREAD_UNCHANGED)
        alpha = piece[:, :, 3]
        ys, xs = np.where(alpha > 0)
        x0, x1 = int(xs.min()), int(xs.max())
        y0, y1 = int(ys.min()), int(ys.max())
        crop = piece[y0 : y1 + 1, x0 : x1 + 1, :]
        result = cv2.matchTemplate(bg[:, :, :3], crop[:, :, :3], cv2.TM_CCORR_NORMED, mask=crop[:, :, 3])
        _, score, _, loc = cv2.minMaxLoc(result)
        return {"x": float(loc[0]), "y": 5.0, "score": float(score)}

    def ca_jwt_token_logon(self, jwt_token: str) -> dict[str, Any]:
        response = self.session.post(
            f"{H5_BASE_URL}/jwtToken.logon",
            data=urlencode(
                {
                    "dataSource": "portal",
                    "authenType": "JwtTokenAuthen",
                    "implementClass": "small.danfer.sso.auth.JwtTokenAuthenticator",
                    "jwtToken": jwt_token,
                }
            ),
            headers={
                "Content-Type": "application/x-www-form-urlencoded",
                "User-Agent": (
                    "Mozilla/5.0 (iPhone; CPU iPhone OS 15_8_5 like Mac OS X) "
                    "AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 Html5Plus/1.0 (Immersed/20) uni-app"
                ),
            },
            timeout=self.timeout,
            allow_redirects=False,
        )
        payload = {
            "status_code": response.status_code,
            "location": response.headers.get("Location", ""),
        }
        self._record("jwtToken.logon", payload)
        return payload

    def ca_get_sso_auth_code(self, provider_id: str = MINIAPP_APP_ID) -> str:
        response = self.session.get(
            f"{H5_BASE_URL}/sso.action",
            params={"providerId": provider_id},
            headers={
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "User-Agent": (
                    "Mozilla/5.0 (iPhone; CPU iPhone OS 15_8_5 like Mac OS X) "
                    "AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 Html5Plus/1.0 (Immersed/20) uni-app"
                ),
                "Referer": f"{H5_BASE_URL}/portal/newPerson/mobile_logonPassword_H5_Step1V1.jsp?loginType=person",
            },
            timeout=self.timeout,
        )
        match = re.search(r'name="code"\s+value="([^"]+)"', response.text)
        if not match:
            raise RuntimeError("未解析到 authCode")
        auth_code = match.group(1)
        self._record("sso.action", {"authCode": auth_code})
        return auth_code

    def get_app_auth_user_by_auth_code(self, auth_code: str) -> dict[str, Any]:
        response = self.session.get(
            f"{MINIAPP_BASE_URL}/xs-api/szl-center-system/authUser/getAppAuthUserByAuthCode",
            params={"authCode": auth_code},
            headers=self.miniapp_headers(),
            timeout=self.timeout,
        )
        data = response.json()
        self._record("getAppAuthUserByAuthCode", data)
        return data

    def get_service_token(self, jwt_token: str, access_token: str) -> dict[str, Any]:
        response = self.session.get(
            f"{MINIAPP_BASE_URL}/xs-api/szl-center-system/authUser/getServiceToken",
            params={"jwtToken": jwt_token},
            headers={
                "scca-token-id": access_token,
                "Content-Type": "application/json",
                "Accept": "*/*",
                "User-Agent": (
                    "Mozilla/5.0 (iPhone; CPU iPhone OS 15_8_5 like Mac OS X) "
                    "AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 Html5Plus/1.0 (Immersed/20) uni-app"
                ),
            },
            timeout=self.timeout,
        )
        data = response.json()
        self._record("getServiceToken", data)
        return data

    def life_uni_login(self, service_code: str) -> dict[str, Any]:
        response = self.session.post(
            "https://life.snszyl.com/api/auth/cons/uniLogin",
            json={"code": service_code},
            headers={
                "Content-Type": "application/json",
                "Origin": "https://life.snszyl.com",
                "Referer": "https://life.snszyl.com/app/consumer-ui/",
                "Accept": "*/*",
                "User-Agent": (
                    "Mozilla/5.0 (iPhone; CPU iPhone OS 15_8_5 like Mac OS X) "
                    "AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 Html5Plus/1.0 (Immersed/20) uni-app"
                ),
            },
            timeout=self.timeout,
        )
        payload = response.json()
        data = {
            "json": payload,
            "accessToken": ((payload.get("data") or {}).get("accessToken")) if isinstance(payload, dict) else "",
            "authorization_cookie": response.cookies.get("Authorization") or "",
        }
        self._record("life/uniLogin", data)
        return data

    def exchange_portal_jwt_to_life_access_token(self, portal_jwt_token: str) -> dict[str, Any]:
        self.ca_jwt_token_logon(portal_jwt_token)
        auth_code = self.ca_get_sso_auth_code()
        app_auth = self.get_app_auth_user_by_auth_code(auth_code)
        content = app_auth.get("content") or {}
        access_token = str(content.get("token", ""))
        app_jwt_token = str(content.get("jwtToken", ""))
        if not access_token or not app_jwt_token:
            raise RuntimeError("未获取到小程序 token/jwtToken")
        service_token = self.get_service_token(app_jwt_token, access_token)
        service_code = str(service_token.get("content", ""))
        if not service_code:
            raise RuntimeError("未获取到 serviceToken")
        life_login = self.life_uni_login(service_code)
        return {"lifeAccessToken": life_login.get("accessToken", ""), "lifeUniLogin": life_login}

    @staticmethod
    def _timestamp_ms() -> int:
        import time

        return int(time.time() * 1000)

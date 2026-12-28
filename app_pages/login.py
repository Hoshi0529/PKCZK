import base64
from pathlib import Path

import streamlit as st

from back.auth import (
    AuthenticationError,
    authenticate_account,
    get_account_session,
    validate_account_input,
)
from ui.auth_persistence import cookie_controller, persist_auth_session, restore_auth_client
from ui.layout import configure_page


LOGIN_ARTWORK_FILES = {
    "tatsugiri": "tatsugiri.png",
    "chandelure": "chandelure.png",
    "eevee": "eevee.png",
    "pikachu": "pikachu.png",
}


@st.cache_data(ttl=86400, show_spinner=False)
def get_pokemon_artwork() -> dict[str, str]:
    asset_dir = Path(__file__).resolve().parents[1] / "ui" / "assets" / "pokemon" / "login"
    return {
        pokemon: "data:image/png;base64," + base64.b64encode(
            (asset_dir / filename).read_bytes()
        ).decode("ascii")
        for pokemon, filename in LOGIN_ARTWORK_FILES.items()
    }


def _open_after_authentication() -> None:
    st.switch_page("app_pages/pokemon_selection.py")


def render() -> None:
    configure_page("推しポケラボ | ログイン", "login.css")

    if st.session_state.pop("clear_setting_fields_on_login", False):
        for key in (
            "settings_new_email",
            "settings_new_username",
            "settings_current_password",
            "settings_new_password",
            "settings_confirm_password",
            "settings_password_reauth_nonce",
        ):
            st.session_state.pop(key, None)

    mode = st.session_state.get("account_mode", "ログイン")
    is_registering = mode == "新規登録"
    visual_mode_class = "register-mode" if is_registering else "login-mode"
    left, right = st.columns([1, 1], gap=None)

    with left:
        pokemon_artwork = get_pokemon_artwork()
        if is_registering:
            artwork_html = (
                f'<img class="eevee-art" src="{pokemon_artwork["eevee"]}" alt="イーブイ">'
                f'<img class="pikachu-art" src="{pokemon_artwork["pikachu"]}" alt="ピカチュウ">'
            )
        else:
            artwork_html = (
                f'<img class="tatsugiri-art" src="{pokemon_artwork["tatsugiri"]}" alt="シャリタツ">'
                f'<img class="chandelure-art" src="{pokemon_artwork["chandelure"]}" alt="シャンデラ">'
            )

        st.markdown(
            f"""
            <div class="brand">
                <span class="brand-mark" aria-hidden="true">✦</span>
                <span class="brand-name">推しポケラボ</span>
                <span class="brand-version">v1.2.0</span>
            </div>
            <h1 class="hero-title">好きなポケモンと、<br><span class="hero-title-final-line">勝つ方法を見つけよう。</span></h1>
            <div class="visual-stage {visual_mode_class}">
                <span class="orbit orbit-one"></span>
                <span class="orbit orbit-two"></span>
                <span class="spark spark-one">✦</span>
                <span class="spark spark-two">✧</span>
                <div class="team-art">{artwork_html}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with right:
        if st.session_state.pop("clear_account_passwords", False):
            st.session_state.pop("account_password", None)
            st.session_state.pop("account_confirm_password", None)

        try:
            controller = cookie_controller()
            client = restore_auth_client(controller)
        except AuthenticationError as error:
            st.error(str(error))
            return

        try:
            session = get_account_session(client)
            if session and session.user:
                persist_auth_session(controller, client)
        except AuthenticationError as error:
            st.error(str(error))
            session = None

        if session and session.user:
            # A fresh login yields once before this rerun, giving the browser time
            # to apply the cookie component update before the page switch.
            st.session_state.pop("auth_cookie_write_pending", None)
            _open_after_authentication()

        notice = st.session_state.pop("account_notice", None)
        if notice:
            st.info(notice)

        st.markdown(
            (
                '<h2 class="form-heading">はじめまして</h2>'
                '<p class="form-subtitle">相棒との作戦会議を、ここから始めましょう。</p>'
                if is_registering
                else '<h2 class="form-heading">おかえりなさい</h2>'
                '<p class="form-subtitle">相棒との作戦会議を、続けましょう。</p>'
            ),
            unsafe_allow_html=True,
        )

        mode = st.segmented_control(
            "アカウント",
            options=["新規登録", "ログイン"],
            default="ログイン",
            width="stretch",
            label_visibility="collapsed",
            key="account_mode",
        )
        is_registering = mode == "新規登録"

        with st.form("account_form", border=False):
            username = ""
            if is_registering:
                username = st.text_input(
                    "ユーザー名", placeholder="例：ピカチュウ好き", max_chars=50,
                    key="account_username",
                )
            email = st.text_input("メールアドレス", placeholder="you@example.com", key="account_email")
            password = st.text_input(
                "パスワード", type="password", placeholder="8文字以上", key="account_password"
            )
            confirm_password = ""
            if is_registering:
                confirm_password = st.text_input(
                    "パスワード（確認）",
                    type="password",
                    placeholder="もう一度入力してください",
                    key="account_confirm_password",
                )
            submitted = st.form_submit_button(
                "新規登録" if is_registering else "ログイン",
                use_container_width=True,
            )

        st.markdown(
            '<div class="auth-footer">ご利用規約 <span>·</span> プライバシーポリシー</div>',
            unsafe_allow_html=True,
        )

        if submitted:
            error = validate_account_input(
                email, password, is_registering, confirm_password, username=username
            )
            if error:
                st.error(error)
            else:
                try:
                    with st.spinner("新規登録しています..." if is_registering else "ログインしています..."):
                        result = authenticate_account(
                            client, email, password, is_registering, username=username
                        )
                except AuthenticationError as error:
                    st.error(str(error))
                else:
                    st.session_state.clear_account_passwords = True
                    if result.user and result.session:
                        persist_auth_session(controller, client)
                        st.session_state.auth_cookie_write_pending = True
                        st.rerun()
                    else:
                        st.session_state.account_notice = result.notice
                    st.rerun()


render()

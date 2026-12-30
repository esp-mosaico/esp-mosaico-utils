"""Exercise the standard page with a second, synthetic consumer."""
from pathlib import Path
import shutil
import subprocess

import pytest

WEB = Path(__file__).resolve().parents[1] / "components/esp_mosaico_settings_web"
PROFILE = """
mosaicoSetup({
  name: ["天气 & <城市>", "Weather & <city>"],
  fields: [
    {id: "city", label: ["城市", "City"], validate: v => v.length <= 12,
     error: ["城市名太长", "City is too long"]},
    {id: "weather_token", label: ["令牌", "Token"], sensitive: true}
  ],
  encode: ({values}) => JSON.stringify(values)
});
"""


def render(tmp_path, profile):
    cmake = shutil.which("cmake")
    if not cmake:
        pytest.skip("CMake required")
    source = tmp_path / "weather profile.js"
    output = tmp_path / "test page.html"
    source.write_text(profile, encoding="utf-8")
    subprocess.run([cmake, f"-DPROFILE={source}", f"-DOUTPUT={output}", "-P", WEB / "page.cmake"],
                   check=True, capture_output=True, timeout=10)
    return output.read_text(encoding="utf-8")


def test_render_offline_page(tmp_path):
    html = render(tmp_path, PROFILE)
    assert PROFILE in html
    assert "MosaicoLan" in html and "Mosaico · 应用与设备设置" in html
    assert "@MOSAICO_" not in html and "<script src=" not in html
    assert render(tmp_path, PROFILE.replace("Weather", "Forecast")) != html
    with pytest.raises(subprocess.CalledProcessError):
        render(tmp_path, "/* </ScRiPt> */")


def test_weather_profile_in_browser(tmp_path):
    api = pytest.importorskip("playwright.sync_api")
    html = render(tmp_path, PROFILE)
    origin = "http://192.168.4.1"
    token = "ab" * 16
    submitted = []

    def handle(route):
        req = route.request
        if req.url == origin + "/setup":
            return route.fulfill(body=html, content_type="text/html; charset=utf-8")
        assert req.url == origin + "/session" and req.method == "POST"
        assert req.headers["x-mosaico-session"] == token
        if req.post_data == "status":
            reply = "saved" if submitted else "empty"
        elif req.post_data == "identity":
            reply = "Mosaico-A123"
        else:
            submitted.append(req.post_data_json)
            reply = "pending"
        route.fulfill(body=reply)

    with api.sync_playwright() as driver:
        try:
            browser = driver.chromium.launch()
        except api.Error as exc:
            if "Executable doesn't exist" in str(exc):
                pytest.skip("Playwright Chromium is not installed")
            raise
        page = browser.new_page(viewport={"width": 320, "height": 640}, locale="zh-CN")
        page.set_default_timeout(5000)
        page.route("**/*", handle)
        page.goto(origin + "/setup#" + token)
        api.expect(page.locator("#city")).to_be_visible()
        assert page.url == origin + "/setup"
        assert page.locator("#systemSettings").is_hidden()
        assert page.locator("#remove").is_hidden()
        assert page.locator("#weather_token").get_attribute("type") == "password"
        page.fill("#city", "1234567890123")
        page.click("#save")
        api.expect(page.locator("#warning")).to_have_text("城市名太长")
        assert not submitted
        page.click("#language")
        api.expect(page.locator("#appScope")).to_have_text("Current app · Weather & <city>")
        assert page.locator("#appScope city").count() == 0
        page.fill("#city", "Paris")
        page.fill("#weather_token", "synthetic-only")
        page.click("#save")
        api.expect(page.locator("#status")).to_contain_text("Review the changes")
        assert page.input_value("#weather_token") == ""
        api.expect(page.locator("#status")).to_have_text("Saved on this device.")
        assert submitted == [{"city": "Paris", "weather_token": "synthetic-only"}]
        browser.close()

import json
from pathlib import Path
import flet as ft
import httpx

AREA_URL = "https://www.jma.go.jp/bosai/common/const/area.json"
FORECAST_URL_TEMPLATE = "https://www.jma.go.jp/bosai/forecast/data/forecast/{code}.json"

# 気象庁APIで単独のforecast JSONが存在しない地域の親コード対応表
FALLBACK_FORECAST_CODE = {
    "014030": "014100",  # 十勝地方 -> 釧路・根室・十勝（014100.json）
    "460040": "460100",  # 奄美地方 -> 鹿児島県（460100.json）
}

# パス設定（src/assets 配下のファイルを参照）
BASE_DIR = Path(__file__).resolve().parent
ASSETS_DIR = BASE_DIR / "assets"
WEATHER_CODE_PATH = ASSETS_DIR / "天気コード.json"


def load_weather_codes() -> dict:
    if WEATHER_CODE_PATH.exists():
        with open(WEATHER_CODE_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def main(page: ft.Page):
    page.title = "気象庁 天気予報アプリ"
    page.theme_mode = ft.ThemeMode.LIGHT
    page.padding = 0
    page.window.width = 1000
    page.window.height = 700

    weather_codes = load_weather_codes()

    # UIパーツの参照
    selected_area_title = ft.Text("左のリストから地域を選択してください", size=24, weight=ft.FontWeight.BOLD)
    report_meta_text = ft.Text("", size=12, color=ft.Colors.GREY_600)
    forecast_cards_row = ft.Row(wrap=True, spacing=16, run_spacing=16)
    loading_ring = ft.ProgressRing(visible=False)
    area_list_view = ft.ListView(expand=True, spacing=2, padding=8)

    def get_weather_info(code: str) -> tuple[str, str]:
        """天気コードから (SVGファイル名, 日本語天気名) を返す"""
        info = weather_codes.get(str(code))
        if info and len(info) >= 4:
            return info[0], info[3]
        return "100.svg", f"天気コード: {code}"

    def on_select_area(e, code: str, name: str):
        selected_area_title.value = f"{name} の天気予報"
        report_meta_text.value = "データを取得中..."
        forecast_cards_row.controls.clear()
        loading_ring.visible = True
        page.update()

        try:
            # 特殊地域（十勝地方など）は親のJSONを取得する
            fetch_code = FALLBACK_FORECAST_CODE.get(code, code)
            url = FORECAST_URL_TEMPLATE.format(code=fetch_code)
            res = httpx.get(url, timeout=10.0)
            res.raise_for_status()
            data = res.json()

            # 短期予報（直近数日分）のデータを抽出
            short_term = data[0]
            publishing_office = short_term.get("publishingOffice", "")
            report_datetime = short_term.get("reportDatetime", "")
            report_meta_text.value = f"発表: {publishing_office} ({report_datetime[:16].replace('T', ' ')})"

            time_series = short_term["timeSeries"]
            weather_series = time_series[0]
            time_defines = weather_series["timeDefines"]

            # 複数地域が含まれるJSON（014100.jsonなど）の場合、該当地域（例: 十勝地方）を探す
            areas_list = weather_series["areas"]
            area_weather = areas_list[0]
            for a in areas_list:
                a_name = a.get("area", {}).get("name", "")
                if name in a_name or a_name in name:
                    area_weather = a
                    break

            area_subname = area_weather.get("area", {}).get("name", name)
            codes = area_weather.get("weatherCodes", [])
            weathers = area_weather.get("weathers", [])

            # timeSeries[2]: 気温（存在する場合）
            temps_map = {}
            if len(time_series) > 2 and "areas" in time_series[2]:
                temp_series = time_series[2]
                temp_times = temp_series.get("timeDefines", [])
                temp_areas = temp_series["areas"]
                target_temp_area = temp_areas[0]
                for ta in temp_areas:
                    ta_name = ta.get("area", {}).get("name", "")
                    if "帯広" in ta_name and code == "014030":
                        target_temp_area = ta
                        break
                temp_vals = target_temp_area.get("temps", [])
                for t_str, val in zip(temp_times, temp_vals):
                    date_key = t_str[:10]
                    temps_map.setdefault(date_key, []).append(val)

            # 日ごとのカードを生成
            for i, time_str in enumerate(time_defines):
                date_label = time_str[:10]
                w_code = codes[i] if i < len(codes) else ""
                w_detail = weathers[i] if i < len(weathers) else ""
                svg_file, w_short = get_weather_info(w_code)

                # 気温表示の組み立て
                day_temps = temps_map.get(date_label, [])
                if len(day_temps) >= 2:
                    temp_text = f"最低 {day_temps[0]}℃ / 最高 {day_temps[1]}℃"
                elif len(day_temps) == 1:
                    temp_text = f"気温 {day_temps[0]}℃"
                else:
                    temp_text = "気温データなし"

                # SVGファイルを直接パスで指定して確実に表示する
                svg_path = str(ASSETS_DIR / "weather" / svg_file)

                card = ft.Container(
                    width=240,
                    padding=16,
                    bgcolor=ft.Colors.WHITE,
                    border_radius=12,
                    border=ft.Border.all(1, ft.Colors.GREY_300),
                    shadow=ft.BoxShadow(
                        blur_radius=8,
                        color=ft.Colors.with_opacity(0.08, ft.Colors.BLACK),
                        offset=ft.Offset(0, 2),
                    ),
                    content=ft.Column(
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=8,
                        controls=[
                            ft.Text(date_label, size=16, weight=ft.FontWeight.BOLD, color=ft.Colors.BLUE_900),
                            ft.Text(area_subname, size=12, color=ft.Colors.GREY_600),
                            ft.Image(
                                src=svg_path,
                                width=80,
                                height=80,
                            ),
                            ft.Text(w_short, size=15, weight=ft.FontWeight.W_600),
                            ft.Text(
                                w_detail.replace(" ", " "),
                                size=12,
                                color=ft.Colors.GREY_700,
                                text_align=ft.TextAlign.CENTER,
                            ),
                            ft.Divider(height=8, color=ft.Colors.GREY_200),
                            ft.Text(temp_text, size=13, weight=ft.FontWeight.BOLD, color=ft.Colors.DEEP_ORANGE_700),
                        ],
                    ),
                )
                forecast_cards_row.controls.append(card)

        except Exception as ex:
            report_meta_text.value = f"エラーが発生しました: {ex}"

        finally:
            loading_ring.visible = False
            page.update()

    def load_areas():
        """気象庁APIから地域リスト(offices)を取得してサイドバーに表示"""
        try:
            res = httpx.get(AREA_URL, timeout=10.0)
            res.raise_for_status()
            area_data = res.json()
            offices = area_data.get("offices", {})

            for code, info in sorted(offices.items()):
                name = info.get("name", "")
                area_list_view.controls.append(
                    ft.ListTile(
                        title=ft.Text(name, size=14),
                        subtitle=ft.Text(f"コード: {code}", size=11, color=ft.Colors.GREY_500),
                        dense=True,
                        on_click=lambda e, c=code, n=name: on_select_area(e, c, n),
                    )
                )
        except Exception as ex:
            area_list_view.controls.append(
                ft.Text(f"地域リストの取得に失敗しました:\n{ex}", color=ft.Colors.RED)
            )
        page.update()

    # レイアウト構築（左：地域一覧、右：天気予報表示）
    sidebar = ft.Container(
        width=260,
        bgcolor=ft.Colors.BLUE_GREY_50,
        border=ft.Border.only(right=ft.BorderSide(1, ft.Colors.GREY_300)),
        content=ft.Column(
            spacing=0,
            controls=[
                ft.Container(
                    padding=16,
                    bgcolor=ft.Colors.BLUE_700,
                    width=260,
                    content=ft.Text("地域を選択", color=ft.Colors.WHITE, size=16, weight=ft.FontWeight.BOLD),
                ),
                area_list_view,
            ],
        ),
    )

    main_content = ft.Container(
        expand=True,
        padding=24,
        bgcolor=ft.Colors.GREY_50,
        content=ft.Column(
            scroll=ft.ScrollMode.AUTO,
            spacing=12,
            controls=[
                selected_area_title,
                report_meta_text,
                loading_ring,
                forecast_cards_row,
            ],
        ),
    )

    page.add(
        ft.Row(
            expand=True,
            spacing=0,
            controls=[sidebar, main_content],
        )
    )

    load_areas()


if __name__ == "__main__":
    ft.run(main, assets_dir=str(ASSETS_DIR))
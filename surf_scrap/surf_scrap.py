import re
import requests
import pandas as pd
from pathlib import Path

def scrape_and_save(url: str, csv_path: str) -> pd.DataFrame:
    """
    Scrape surf-report (URL spot) and save the resulting dataframe to CSV at csv_path.

    Output columns (as required):
      - day
      - hour
      - waves_size        (e.g. "0.8 - 1.3")
      - wind_speed        (int)
      - wind_direction    (e.g. "Orientation vent Nord Ouest")

    Logic:
      - Extract from the internal dump indexed by datetime (robust vs visual HTML parsing)
      - Keep only hours actually displayed on the page (robust, no hardcoded hours)
      - Keep only the first 7 chronological days
      - Drop incomplete rows
      - Save to CSV
    """

    def deg_to_french_compass(deg: float) -> str:
        dirs = [
            "Nord", "Nord Nord Est", "Nord Est", "Est Nord Est",
            "Est", "Est Sud Est", "Sud Est", "Sud Sud Est",
            "Sud", "Sud Sud Ouest", "Sud Ouest", "Ouest Sud Ouest",
            "Ouest", "Ouest Nord Ouest", "Nord Ouest", "Nord Nord Ouest"
        ]
        deg = deg % 360
        idx = int((deg + 11.25) // 22.5) % 16
        return dirs[idx]

    def scrape_surf_report(u: str) -> pd.DataFrame:
        html_dump = requests.get(u, headers={"User-Agent": "Mozilla/5.0"}, timeout=30).text

        dt_pattern = re.compile(r'\["(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})"\]=>', re.MULTILINE)
        matches = list(dt_pattern.finditer(html_dump))
        if not matches:
            raise ValueError("Impossible de trouver les blocs datetime dans la page (pattern introuvable).")

        def grab(block: str, name: str):
            m = re.search(rf'\["{name}"\]=>\s*string\(\d+\)\s*"([^"]+)"', block)
            return m.group(1) if m else None

        def to_float(x):
            if x is None:
                return None
            x = x.strip()
            if x in ("", "-"):
                return None
            try:
                return float(x.replace(",", "."))
            except:
                return None

        rows = []
        for i, m in enumerate(matches):
            dt_str = m.group(1)
            start = m.start()
            end = matches[i + 1].start() if i + 1 < len(matches) else min(len(html_dump), start + 6000)
            block = html_dump[start:end]

            vent = to_float(grab(block, "ventMoyen"))
            dir_deg = to_float(grab(block, "directionVent"))
            hp = to_float(grab(block, "houlePrimaire"))
            hs = to_float(grab(block, "houleSecondaire"))

            vals = [v for v in (hp, hs) if v is not None]
            wave_min = min(vals) if vals else None
            wave_max = max(vals) if vals else None

            wind_dir_txt = deg_to_french_compass(dir_deg) if dir_deg is not None else None

            rows.append({
                "datetime": dt_str,
                "wave_min": wave_min,
                "wave_max": wave_max,
                "wind_speed": vent,
                "wind_direction": wind_dir_txt
            })

        df_local = pd.DataFrame(rows)
        df_local["datetime"] = pd.to_datetime(df_local["datetime"], errors="coerce")
        df_local = df_local.dropna(subset=["datetime"]).sort_values("datetime").reset_index(drop=True)
        return df_local

    def get_displayed_hours(u: str) -> set[str]:
        html_vis = requests.get(u, headers={"User-Agent": "Mozilla/5.0"}, timeout=30).text
        html_vis = re.sub(r"\b([01]\d|2[0-3]):[0-5]\d:[0-5]\d\b", " ", html_vis)
        return set(m.group(0) for m in re.finditer(r"\b([01]\d|2[0-3]):[0-5]\d\b", html_vis))

    df_raw = scrape_surf_report(url)

    jours = ["Lundi","Mardi","Mercredi","Jeudi","Vendredi","Samedi","Dimanche"]
    mois  = ["Janvier","Février","Mars","Avril","Mai","Juin","Juillet","Août","Septembre","Octobre","Novembre","Décembre"]

    df_raw["day"]  = df_raw["datetime"].apply(lambda d: f"{jours[d.weekday()]} {d.day} {mois[d.month-1]}")
    df_raw["hour"] = df_raw["datetime"].dt.strftime("%H:%M")

    hours_displayed = get_displayed_hours(url)
    hours_displayed = hours_displayed.intersection(set(df_raw["hour"].unique()))
    if hours_displayed:
        df_raw = df_raw[df_raw["hour"].isin(hours_displayed)].copy()

    df_raw = df_raw.sort_values("datetime").reset_index(drop=True)

    df_raw["date_only"] = df_raw["datetime"].dt.date
    days_7 = df_raw["date_only"].dropna().unique()[:7]
    df_7 = df_raw[df_raw["date_only"].isin(days_7)].copy()

    df_7 = df_7.dropna(subset=["wave_min", "wave_max", "wind_speed", "wind_direction"]).copy()

    df_7["waves_size"] = df_7.apply(lambda r: f"{r['wave_min']:.1f} - {r['wave_max']:.1f}", axis=1)
    df_7["wind_speed"] = df_7["wind_speed"].round(0).astype(int)
    df_7["wind_direction"] = df_7["wind_direction"].apply(lambda d: f"Orientation vent {d}")

    df_final = df_7[["day", "hour", "waves_size", "wind_speed", "wind_direction", "datetime"]].copy()
    df_final = df_final.sort_values("datetime").reset_index(drop=True)

    df_out = df_final.drop(columns=["datetime"])

    csv_path = Path(csv_path)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    df_out.to_csv(csv_path, index=False, encoding="utf-8")

    return df_out
import argparse
from surf_scrap import scrape_and_save

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    df = scrape_and_save(args.url, args.out)
    print(f"✅ Done. {len(df)} rows saved to: {args.out}")

if __name__ == "__main__":
    main()

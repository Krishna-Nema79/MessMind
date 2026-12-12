import os
from app import create_app

app = create_app()

if __name__ == "__main__":
    # Run development server
    port = int(os.getenv("PORT", 5000))
    debug = os.getenv("FLASK_DEBUG", "True").lower() in ("true", "1", "t")
    print(f"Starting MessMind (Weight-Based Mess Meal Logging & Waste Tracking) on http://127.0.0.1:{port}")
    app.run(host="0.0.0.0", port=port, debug=debug)

## Installation

There are multiple ways to install and deploy the Mawaqi API depending on your preferences and requirements.

1. **Using Source Code and Running Python:**

   - Clone the repository from [GitHub](https://github.com/Redouane1070/mawaqit-garmin-api).
   - Ensure you have Python installed on your system (version 3.11 or higher; CI runs on 3.14).
   - Navigate to the project directory.
   - Create virtual environment `python -m venv env` or `python3 -m venv env`.
   - Activate the virtual environment `source env/bin/activate`.
   - Install dependencies using pip: `pip install -r requirements.txt` or `pip3 install -r requirements.txt`.
   - Run the API using the following command: `uvicorn main:app --host 0.0.0.0 --port 8000`.
   - The API will be accessible at `http://localhost:8000`.

2. **Using Docker Compose (with Redis):**

   - Copy `.env.example` to `.env` and configure `ENABLE_REDIS=true` and `REDIS_URI=redis://mawaqit-api-redis:6379`.
   - Run `docker compose up --build -d`.
   - Check `http://localhost/health` to verify the service is up.

3. **Using Docker to Build Image from Source:**

   - Ensure you have Docker installed on your system.
   - Clone the repository from [GitHub](https://github.com/Redouane1070/mawaqit-garmin-api).
   - Navigate to the project directory.
   - Build the Docker image using the provided Dockerfile: `docker build -t mawaqit-garmin-api .`.
   - Run the Docker container: `docker run -d --name mawaqit-garmin-api -p 8000:10000 mawaqit-garmin-api`.
   - The API will be accessible at `http://localhost:8000`.

Choose the installation method that best suits your environment and preferences.

> **⚠️ Important:** If you are **self-hosting** this API, it is **highly recommended to enable bearer token authentication** to protect your instance. See the [Security & Authentication](/docs/security.md) guide for details.

**API Documentation:**

You can find the API documentation at the path `/docs` relative to your API's base URL. It's an OpenAPI documentation generated automatically from FastAPI.

## Next Steps

- [Security & Authentication Setup](/docs/security.md)
- [Activating Redis](/docs/redis_activation.md)

# User Management System 

Stateless User Management API built with FastAPI, PostgreSQL, Redis, and RabbitMQ. 

Tech Stack
* Backend: Python 3.12, FastAPI
* Database: PostgreSQL 15 
* Caching: Redis
* Message Broker: RabbitMQ
* Containerization: Docker 

Project Structure
.
├── CoreBackend.py           # Main API logic & DB routing
├── notification_service.py  # Background worker (RabbitMQ)
├── Dockerfile               # Production build
├── docker-compose.yml       # Full infrastructure 
├── requirements.txt         # Python dependencies
└── README.txt               # We are here

How to Run
1. Clone the project and ensure you have Docker Desktop installed.
2. Start the entire stack using Docker Compose:
   docker-compose up --build
3. Access the API:
   * API Documentation : http://localhost:8000/docs
   * Health Check: http://localhost:8000/health
   * RabbitMQ Management: http://localhost:15672 
4. Have fun!!!

Key Features
* All session and temporary data are stored in Redis.
* Implements Read Replicas by routing all POST/DELETE requests to a Primary database and GET requests to a Replica.
* Uses RabbitMQ to offload heavy tasks from the main request-response cycle.
* Utilizes Denormalization to store metadata, eliminating expensive JOIN operations.

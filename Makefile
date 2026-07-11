.PHONY: help build up down restart logs clean test migrate backup restore

# Default target
help:
	@echo "Outbound Call Agent - Docker Commands"
	@echo ""
	@echo "Available commands:"
	@echo "  make build        - Build Docker images"
	@echo "  make up           - Start all services"
	@echo "  make down         - Stop all services"
	@echo "  make restart      - Restart all services"
	@echo "  make logs         - View logs (all services)"
	@echo "  make logs-app     - View application logs"
	@echo "  make logs-db      - View database logs"
	@echo "  make clean        - Remove containers and volumes (⚠️  deletes data)"
	@echo "  make migrate      - Run database migrations"
	@echo "  make migrate-down - Rollback last migration"
	@echo "  make shell        - Access application shell"
	@echo "  make db-shell     - Access PostgreSQL shell"
	@echo "  make backup       - Create database backup"
	@echo "  make health       - Check application health"
	@echo "  make ps           - Show running containers"
	@echo "  make stats        - Show container resource usage"
	@echo ""

# Build images
build:
	docker-compose build --no-cache

# Start services
up:
	docker-compose up -d
	@echo "Waiting for services to start..."
	@sleep 5
	@make health

# Stop services
down:
	docker-compose down

# Restart services
restart:
	docker-compose restart

# View all logs
logs:
	docker-compose logs -f

# View app logs
logs-app:
	docker-compose logs -f app

# View database logs
logs-db:
	docker-compose logs -f postgres

# Clean everything (including volumes)
clean:
	@echo "⚠️  This will delete all data. Press Ctrl+C to cancel..."
	@sleep 5
	docker-compose down -v
	docker system prune -f

# Run migrations
migrate:
	docker-compose exec app alembic upgrade head

# Rollback migration
migrate-down:
	docker-compose exec app alembic downgrade -1

# Access application shell
shell:
	docker-compose exec app /bin/sh

# Access database shell
db-shell:
	docker-compose exec postgres psql -U $${POSTGRES_USER:-callagent} -d $${POSTGRES_DB:-call_agent}

# Create database backup
backup:
	@mkdir -p backups
	docker-compose exec -T postgres pg_dump -U $${POSTGRES_USER:-callagent} $${POSTGRES_DB:-call_agent} > backups/backup_$$(date +%Y%m%d_%H%M%S).sql
	@echo "Backup created in backups/"

# Check health
health:
	@echo "Checking application health..."
	@curl -f http://localhost:8010/health && echo "\n✅ Application is healthy" || echo "\n❌ Health check failed"

# Show running containers
ps:
	docker-compose ps

# Show resource usage
stats:
	docker stats --no-stream

# First time setup
setup:
	@echo "Setting up Outbound Call Agent..."
	@if [ ! -f .env ]; then \
		cp .env.example .env; \
		echo "⚠️  .env file created. Please edit it with your credentials!"; \
		exit 1; \
	fi
	@make build
	@make up
	@echo "Waiting for database..."
	@sleep 10
	@make migrate
	@make health
	@echo "✅ Setup complete!"
	@echo "Access API documentation at: http://localhost:8010/docs"

# Run in development mode
dev:
	docker-compose up

# Rebuild and restart
rebuild:
	docker-compose down
	docker-compose build --no-cache
	docker-compose up -d
	@sleep 5
	@make migrate
	@make health

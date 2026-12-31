# WebsiteForge — Database Backup and Restore

## Backup (PostgreSQL `pg_dump`)
Create a compressed custom-format backup without interrupting live traffic:
```powershell
pg_dump -h localhost -U postgres -d websiteforge -F c -f "websiteforge_backup_$(Get-Date -Format 'yyyyMMdd_HHmmss').dump"
```

Plain SQL backup:
```powershell
pg_dump -h localhost -U postgres -d websiteforge -f websiteforge_backup.sql
```

## Restore (`pg_restore` / `psql`)
Restore into a target database:
```powershell
createdb -h localhost -U postgres websiteforge_restored
pg_restore -h localhost -U postgres -d websiteforge_restored --no-owner --clean --if-exists websiteforge_backup.dump
```

After restoring, verify Alembic migration head:
```powershell
cd backend
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m alembic upgrade head
```

## Pre-Migration Safety Rule
Always take a `pg_dump` snapshot before running `alembic upgrade head` in production. Never run `alembic downgrade base` on a production database.

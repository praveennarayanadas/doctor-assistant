# Deploy the Doctor Assistant to Azure

This guide deploys the current application to Azure for production:

- Azure Container Registry stores the image.
- Azure Container Apps runs the FastAPI app and the web page.
- Azure Database for PostgreSQL Flexible Server stores clinic data.
- Azure Cache for Redis stores the short-lived chat session.
- Azure Key Vault stores the database URL, Redis URL, OpenAI key, and JWT secret.

The app listens on port `8000`. On startup in Azure it runs database migrations, then Uvicorn. It does not load the local demo patient.

Run the commands from the project directory in PowerShell:

```powershell
cd "C:\AI Projects\doctor-assistant"
```

## Before you start

Install and sign in:

```powershell
az login
az account set --subscription "<subscription-name-or-id>"
```

Docker or Rancher Desktop must be running only if you build the image locally. This guide builds the image in Azure Container Registry, so a local Docker daemon is not required for the build.

Choose names. Registry, PostgreSQL, Redis, and Key Vault names must be globally unique. Use lowercase letters and numbers.

```powershell
$Location = "centralindia"
$ResourceGroup = "rg-doctor-assistant"
$AcrName = "acrdoctorassistant001"
$PostgresName = "psql-doctor-assistant-001"
$RedisName = "redis-doctor-assistant-001"
$KeyVaultName = "kv-doctor-assistant-001"
$EnvironmentName = "cae-doctor-assistant"
$AppName = "doctor-assistant"
$Image = "$AcrName.azurecr.io/doctor-assistant:1.0.0"
```

Create two long passwords and keep them outside Git. `JWT_SECRET` must be at least 16 characters.

```powershell
$PostgresPassword = "<long-random-database-password>"
$JwtSecret = "<long-random-jwt-secret>"
```

## 1. Create the resource group

```powershell
az group create --name $ResourceGroup --location $Location
```

## 2. Create the container registry and build the image

```powershell
az acr create --name $AcrName --resource-group $ResourceGroup --sku Basic --admin-enabled true
az acr build --registry $AcrName --image doctor-assistant:1.0.0 .
```

The build uses the repository `Dockerfile`. Confirm the image exists:

```powershell
az acr repository show-tags --name $AcrName --repository doctor-assistant
```

## 3. Create PostgreSQL

```powershell
az postgres flexible-server create --resource-group $ResourceGroup --name $PostgresName --location $Location --admin-user appadmin --admin-password $PostgresPassword --sku-name Standard_B1ms --tier Burstable --storage-size 32 --version 15 --yes
az postgres flexible-server db create --resource-group $ResourceGroup --server-name $PostgresName --database-name doctor_assistant
```

Allow Azure services to reach the server. The address `0.0.0.0` is the special Azure services rule, not a rule that opens the server to the whole internet.

```powershell
az postgres flexible-server firewall-rule create --resource-group $ResourceGroup --name $PostgresName --rule-name AllowAzureServices --start-ip-address 0.0.0.0 --end-ip-address 0.0.0.0
```

To load clinic data from your own computer, also allow your current public IP:

```powershell
$MyIp = (Invoke-RestMethod https://api.ipify.org)
az postgres flexible-server firewall-rule create --resource-group $ResourceGroup --name $PostgresName --rule-name AllowMyIp --start-ip-address $MyIp --end-ip-address $MyIp
```

Require encrypted database connections:

```powershell
az postgres flexible-server parameter set --resource-group $ResourceGroup --server-name $PostgresName --name require_secure_transport --value on
```

Build the application connection string. URL-encode the password if it contains `@`, `:`, `/`, or `#`.

```text
postgresql+asyncpg://appadmin:<password>@<server>.postgres.database.azure.com:5432/doctor_assistant?ssl=require
```

Get the host name:

```powershell
az postgres flexible-server show --resource-group $ResourceGroup --name $PostgresName --query fullyQualifiedDomainName --output tsv
```

## 4. Create Redis

```powershell
az redis create --resource-group $ResourceGroup --name $RedisName --location $Location --sku Basic --vm-size c0
```

Redis creation can take several minutes. Read the host and access key:

```powershell
az redis show --resource-group $ResourceGroup --name $RedisName --query hostName --output tsv
az redis list-keys --resource-group $ResourceGroup --name $RedisName --query primaryKey --output tsv
```

The production URL uses TLS on port `6380`:

```text
rediss://:<primary-key>@<host-name>:6380/0
```

The application accepts both `redis://` and `rediss://`.

## 5. Store secrets in Key Vault

```powershell
az keyvault create --name $KeyVaultName --resource-group $ResourceGroup --location $Location
```

Store the four runtime secrets. Replace the placeholder values with the connection strings from the previous steps and your OpenAI key.

```powershell
az keyvault secret set --vault-name $KeyVaultName --name database-url --value "postgresql+asyncpg://appadmin:<password>@<server>.postgres.database.azure.com:5432/doctor_assistant?ssl=require"
az keyvault secret set --vault-name $KeyVaultName --name redis-url --value "rediss://:<primary-key>@<host-name>:6380/0"
az keyvault secret set --vault-name $KeyVaultName --name openai-api-key --value "<openai-api-key>"
az keyvault secret set --vault-name $KeyVaultName --name jwt-secret --value $JwtSecret
```

Do not put these values in `.env` and do not commit them.

## 6. Create the Container Apps environment

```powershell
az containerapp env create --name $EnvironmentName --resource-group $ResourceGroup --location $Location
```

## 7. Deploy the application

Get the registry credentials:

```powershell
$AcrUsername = az acr credential show --name $AcrName --query username --output tsv
$AcrPassword = az acr credential show --name $AcrName --query "passwords[0].value" --output tsv
```

Create the app. The command runs migrations and then the web server. It deliberately does not run `python -m app.seed`, because that command inserts the local demo patient.

```powershell
az containerapp create --name $AppName --resource-group $ResourceGroup --environment $EnvironmentName --image $Image --target-port 8000 --ingress external --registry-server "$AcrName.azurecr.io" --registry-username $AcrUsername --registry-password $AcrPassword --cpu 0.5 --memory 1.0Gi --min-replicas 1 --max-replicas 2 --command "sh" --args "-c" "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1" --env-vars APP_ENV=production API_PREFIX=/api/v1 OPENAI_MODEL=gpt-4o-mini OPENAI_TIMEOUT_SECONDS=30 OPENAI_MAX_TOOL_ROUNDS=5 JWT_ISSUER=doctor-assistant JWT_AUDIENCE=doctor-assistant-api DEFAULT_TIMEZONE=Asia/Kolkata LOG_LEVEL=INFO
```

Give the app a managed identity and let it read Key Vault:

```powershell
az containerapp identity assign --name $AppName --resource-group $ResourceGroup --system-assigned
$PrincipalId = az containerapp identity show --name $AppName --resource-group $ResourceGroup --query principalId --output tsv
$VaultId = az keyvault show --name $KeyVaultName --query id --output tsv
az role assignment create --assignee-object-id $PrincipalId --assignee-principal-type ServicePrincipal --role "Key Vault Secrets User" --scope $VaultId
```

Attach the secrets:

```powershell
az containerapp secret set --name $AppName --resource-group $ResourceGroup --secrets "database-url=keyvaultref:https://$KeyVaultName.vault.azure.net/secrets/database-url,identityref:system" "redis-url=keyvaultref:https://$KeyVaultName.vault.azure.net/secrets/redis-url,identityref:system" "openai-api-key=keyvaultref:https://$KeyVaultName.vault.azure.net/secrets/openai-api-key,identityref:system" "jwt-secret=keyvaultref:https://$KeyVaultName.vault.azure.net/secrets/jwt-secret,identityref:system"
az containerapp update --name $AppName --resource-group $ResourceGroup --set-env-vars DATABASE_URL=secretref:database-url REDIS_URL=secretref:redis-url OPENAI_API_KEY=secretref:openai-api-key JWT_SECRET=secretref:jwt-secret
```

The role assignment can take a minute before the new revision starts successfully. If the revision fails immediately, update it again after the role is visible.

Get the public address:

```powershell
az containerapp show --name $AppName --resource-group $ResourceGroup --query properties.configuration.ingress.fqdn --output tsv
```

## 8. Check that it is running

Replace the host with the address from the previous command.

```powershell
Invoke-RestMethod https://<app-name>.<region>.azurecontainerapps.io/health/live
Invoke-RestMethod https://<app-name>.<region>.azurecontainerapps.io/health/ready
```

`/health/live` returns `healthy` when the process is up. `/health/ready` returns `ready` when PostgreSQL accepts a connection.

Read the logs if ready stays `degraded`:

```powershell
az containerapp logs show --name $AppName --resource-group $ResourceGroup --follow
```

Open these URLs in a browser:

- `https://<your-app-host>/`
- `https://<your-app-host>/docs`

## 9. Load production clinic data

Migrations create empty tables. Add the real clinic, doctors, and slots with `psql`. Do not run `python -m app.seed` against production.

Connect from your computer after the firewall allows your IP:

```powershell
psql "host=<server>.postgres.database.azure.com port=5432 dbname=doctor_assistant user=appadmin password=<password> sslmode=require"
```

Insert the clinic and a doctor:

```sql
INSERT INTO clinic_locations (name, address, timezone, active)
VALUES (
  'City Care Hospital',
  '{"city":"Bengaluru","line":"12 Residency Road"}',
  'Asia/Kolkata',
  true
)
RETURNING location_id;

INSERT INTO doctors (display_name, department, specialty, active)
VALUES ('Dr. Meera Iyer', 'Cardiology', 'Cardiology', true)
RETURNING doctor_id;

INSERT INTO doctor_location_modes (doctor_id, location_id, mode)
VALUES (<doctor_id>, <location_id>, 'in_person');

INSERT INTO doctor_slots (doctor_id, location_id, mode, start_at, end_at, status)
VALUES (
  <doctor_id>,
  <location_id>,
  'in_person',
  '2026-12-10 10:00:00+05:30',
  '2026-12-10 10:30:00+05:30',
  'available'
);
```

Create the patient password hash on your machine, from this project, and copy only the hash into SQL:

```powershell
python -c "from app.security.passwords import hash_password; print(hash_password('<a-strong-patient-password>'))"
```

```sql
INSERT INTO patients (identity_subject, full_name, email, password_hash, mobile, status)
VALUES (
  'local|patient@your-clinic.com',
  'Patient Name',
  'patient@your-clinic.com',
  '<hash-from-the-python-command>',
  '9876543210',
  'active'
);
```

Sign in on the public site with that email and password. Create appointments through the site. Do not insert rows directly into `appointments`; the booking path locks the slot and writes the audit record.

## 10. Publish a new version

Build a new tag and point the app at it:

```powershell
az acr build --registry $AcrName --image doctor-assistant:1.0.1 .
az containerapp update --name $AppName --resource-group $ResourceGroup --image "$AcrName.azurecr.io/doctor-assistant:1.0.1"
```

The container command runs `alembic upgrade head` before Uvicorn, so a new image applies new migrations on startup.

## 11. Production checks

- `APP_ENV` is `production`.
- The demo login `patient@example.com` / `patient-dev` does not exist in the production database.
- `OPENAI_API_KEY`, `DATABASE_URL`, `REDIS_URL`, and `JWT_SECRET` are Key Vault secrets, not environment files in the image.
- PostgreSQL requires SSL.
- Redis uses `rediss://` and port `6380`.
- `/health/ready` returns `ready`.
- A patient can sign in, see a doctor, and confirm a slot.
- Backups are enabled on the PostgreSQL server. Flexible Server enables automated backups by default; confirm the retention in the portal.

## What this deployment does not include

The running application signs and checks its own JWT with `JWT_SECRET`. It does not yet validate tokens from Microsoft Entra ID, even though `JWT_JWKS_URL` exists in configuration. Voice input uses the browser microphone; Azure does not receive audio. The outbox table records booking events, and there is no notification worker deployed with this app.

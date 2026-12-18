# Azure resources for the real checks

`main.bicep` creates every Azure resource the aicookbook real checks need, in one resource group.
Create it, run the checks, and **delete it the same day**.

| Resource | Used by | Cost for one day of checks |
|---|---|---|
| Foundry, with 3 deployments: `chat` (gpt-5-mini), `claude` (claude-haiku-5-5), `embedding` (text-embedding-3-small). Also serves Language, Content Safety and Document Intelligence | models, agents, evaluation, safety, documents | Pay per use: cents |
| AI Search, Free tier | search | $0 |
| Storage account, container `aicookbook-example` | storage | Cents |
| Cosmos DB, serverless, database `aicookbook`, containers `example-orders` and `audit-records` | database, audit | Cents |
| Key Vault, test secret `example-secret` (a random value) | secrets | Cents |

API keys are turned off on every resource. You get roles on each resource, and nobody else does.
Phoenix is not on Azure: run it in Docker on your laptop.

## Before you deploy

| Check | Why |
|---|---|
| You have no other Free AI Search service in this subscription | Azure allows 1 Free service per subscription. If you have one, delete it, or deploy with `searchTier=basic` (costs money every hour) |
| Your subscription can use Claude models | Claude in Foundry depends on the subscription type and billing. Region: `eastus2` or `swedencentral` |

## Commands

Run each command yourself, one at a time. `rg-aicookbook-check` is an example name.

1. Sign in:

   ```bash
   az login
   ```

2. Make an empty resource group:

   ```bash
   az group create --name rg-aicookbook-check --location eastus2
   ```

3. See what the deploy would create, before it creates anything (`what-if`). Put in your organization name and two-letter country code:

   ```bash
   az deployment group what-if --resource-group rg-aicookbook-check --template-file main.bicep --parameters developerPrincipalId="$(az ad signed-in-user show --query id -o tsv)" organizationName="<your organization>" countryCode="<GB or US>"
   ```

4. Deploy (the same command with `create`). It takes about 10 minutes:

   ```bash
   az deployment group create --resource-group rg-aicookbook-check --template-file main.bicep --parameters developerPrincipalId="$(az ad signed-in-user show --query id -o tsv)" organizationName="<your organization>" countryCode="<GB or US>"
   ```

5. See the settings for the SDK. Each output has the name of an aicookbook setting:

   ```bash
   az deployment group show --resource-group rg-aicookbook-check --name main --query "properties.outputs" -o yaml
   ```

   Azure changes the letter case of the output names, for example `aicookbooK_CHAT_DEPLOYMENT`. Use the names in upper case, for example `AICOOKBOOK_CHAT_DEPLOYMENT`.

   New roles can take up to 10 minutes to work. Until then, calls can fail with "403 Forbidden".

6. After the checks, delete everything:

   ```bash
   az group delete --name rg-aicookbook-check
   ```

   Azure keeps a deleted Key Vault for 7 days. To deploy again in the same group before that, remove it for good with `az keyvault purge --name <vault name>`.

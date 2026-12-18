// main.bicep: every Azure resource the aicookbook real checks need, in one resource group.
//
// It creates:
//   1. A Microsoft Foundry resource with 3 model deployments (an OpenAI chat model,
//      a Claude model and an embedding model). The same resource also serves
//      Language (PII), Content Safety (with Prompt Shields) and Document Intelligence.
//   2. Azure AI Search
//   3. A Storage account with one container
//   4. Cosmos DB (serverless) with one database and two containers
//   5. Key Vault with one made-up test secret
//   6. Roles, so that ONE person (you) can use all of them
//
// API keys are turned off everywhere. All access goes through Entra ID and roles.
// Deploy it into an empty resource group, and delete the group the same day.
// See README.md in this folder for the commands.

// ---- Part 1: values you pass in ----

@description('Azure region. Claude Haiku can be deployed in eastus2 and swedencentral only.')
@allowed([
  'eastus2'
  'swedencentral'
])
param location string = 'eastus2'

@description('Your object ID in Entra ID. Get it with: az ad signed-in-user show --query id -o tsv')
param developerPrincipalId string

@description('Your organization name. Anthropic needs it for each Claude deployment.')
param organizationName string

@description('Two-letter country code of your organization, for example GB or US. Anthropic needs it.')
param countryCode string

@description('Your industry. Anthropic needs it for each Claude deployment.')
@allowed([
  'technology'
  'finance'
  'healthcare'
  'education'
  'retail'
  'manufacturing'
  'government'
  'media'
  'other'
])
param industry string = 'technology'

@description('AI Search tier. free: one per subscription, $0. basic: costs money every hour.')
@allowed([
  'free'
  'basic'
])
param searchTier string = 'free'

@description('Region for AI Search only. Use another region when the main one has no search capacity (error InsufficientResourcesAvailable).')
param searchLocation string = location

@description('false = skip all 3 model deployments, for example after Azure refused them with "715-123420 unusual activity". Then make them by hand in the Foundry portal.')
param deployModels bool = true

@description('false = skip the Claude deployment, for example when the subscription cannot use Claude yet.')
param deployClaude bool = true

@description('A made-up value for the test secret. Bicep makes a new random one each deploy, so no value is written in this file.')
@secure()
param exampleSecretValue string = newGuid()

// ---- Part 2: names ----

// Some names must be unique in all of Azure.
// uniqueString() makes the same short code each time for the same resource group,
// so a second deploy updates the resources instead of making new ones.
var nameSuffix = uniqueString(resourceGroup().id)
var foundryName = 'aicb-foundry-${nameSuffix}'
var searchName = 'aicb-search-${nameSuffix}'
var storageName = 'aicb${nameSuffix}' // only small letters and numbers, at most 24
var cosmosName = 'aicb-cosmos-${nameSuffix}'
var keyVaultName = 'aicb-kv-${nameSuffix}' // at most 24

// The names the SDK settings and the examples use.
var chatDeploymentName = 'chat'
var claudeDeploymentName = 'claude'
var embeddingDeploymentName = 'embedding'
var storageContainerName = 'aicookbook-example'
var databaseName = 'aicookbook'
var exampleSecretName = 'example-secret'

// IDs of the built-in Azure roles (the same in every Azure tenant).
// Foundry User: call the models, and also Language, Content Safety and Document
// Intelligence (its data actions are "Microsoft.CognitiveServices/*").
var foundryUserRoleId = '53ca6127-db72-4b80-b1b0-d745d6d5456d'
var searchServiceContributorRoleId = '7ca78c08-252a-4471-8644-bb5ff32d4ba0' // create indexes
var searchIndexDataContributorRoleId = '8ebe5a00-799e-43f5-93ac-243d3dce84a7' // load and search documents
var storageBlobDataContributorRoleId = 'ba92f5b4-2d11-453d-a403-e96b0029c9fe' // upload and download files
var keyVaultSecretsUserRoleId = '4633458b-17de-408a-b874-0445c86b69e6' // read secrets
// Cosmos DB has its own data roles. This one reads and writes records.
var cosmosDataContributorRoleId = '00000000-0000-0000-0000-000000000002'

// ---- Part 3: the Foundry resource and the models ----

// A Foundry resource is a Cognitive Services account of kind 'AIServices'.
resource foundry 'Microsoft.CognitiveServices/accounts@2026-09-01' = {
  name: foundryName
  location: location
  kind: 'AIServices'
  sku: {
    name: 'S0'
  }
  properties: {
    // Entra ID sign-in needs a custom subdomain:
    // https://<name>.services.ai.azure.com and https://<name>.cognitiveservices.azure.com
    customSubDomainName: foundryName
    // true = API keys do not work. Only Entra ID tokens work.
    disableLocalAuth: true
    publicNetworkAccess: 'Enabled'
  }
}

// Azure can make only one deployment at a time in a Foundry resource.
// So each deployment waits for the one before it (dependsOn): embedding, then chat, then Claude.
// Found in aikit: without this, the deploy fails with "RequestConflict".

resource embeddingDeployment 'Microsoft.CognitiveServices/accounts/deployments@2026-09-01' = if (deployModels) {
  parent: foundry
  name: embeddingDeploymentName
  sku: {
    // GlobalStandard: pay per token. Capacity is thousands of tokens per minute, not a cost.
    name: 'GlobalStandard'
    capacity: 10
  }
  properties: {
    model: {
      format: 'OpenAI'
      name: 'text-embedding-3-small' // vectors with 1,536 numbers, the SDK default
      version: '1'
    }
    versionUpgradeOption: 'NoAutoUpgrade'
  }
}

resource chatDeployment 'Microsoft.CognitiveServices/accounts/deployments@2026-09-01' = if (deployModels) {
  parent: foundry
  name: chatDeploymentName
  sku: {
    name: 'GlobalStandard'
    capacity: 10
  }
  properties: {
    model: {
      format: 'OpenAI'
      name: 'gpt-5-mini'
      version: '2025-08-07'
    }
    versionUpgradeOption: 'NoAutoUpgrade'
  }
  dependsOn: [
    embeddingDeployment
  ]
}

resource claudeDeployment 'Microsoft.CognitiveServices/accounts/deployments@2026-09-01' = if (deployModels && deployClaude) {
  parent: foundry
  name: claudeDeploymentName
  sku: {
    name: 'GlobalStandard'
    capacity: 10
  }
  properties: {
    model: {
      format: 'Anthropic'
      name: 'claude-haiku-5-5' // the lowest-price Claude model
      version: '1'
    }
    // Anthropic needs these 3 values for each Claude deployment.
    // The Bicep types do not list this property yet, so Bicep shows a warning. Azure accepts it.
    #disable-next-line BCP037
    modelProviderData: {
      organizationName: organizationName
      countryCode: countryCode
      industry: industry
    }
    versionUpgradeOption: 'NoAutoUpgrade'
  }
  dependsOn: [
    chatDeployment
  ]
}

// ---- Part 4: Azure AI Search ----

resource search 'Microsoft.Search/searchServices@2026-11-01' = {
  name: searchName
  location: searchLocation
  sku: {
    name: searchTier
  }
  properties: {
    replicaCount: 1
    partitionCount: 1
    hostingMode: 'Default'
    publicNetworkAccess: 'Enabled'
    // true = API keys do not work. Only Entra ID roles work.
    // (Do not also set authOptions: Azure does not allow both. Found in aikit.)
    disableLocalAuth: true
  }
}

// ---- Part 5: Storage ----

resource storage 'Microsoft.Storage/storageAccounts@2025-06-01' = {
  name: storageName
  location: location
  kind: 'StorageV2'
  sku: {
    name: 'Standard_LRS' // one copy set in one data center: the lowest price
  }
  properties: {
    // false = account keys do not work. Only Entra ID roles work.
    allowSharedKeyAccess: false
    allowBlobPublicAccess: false
    minimumTlsVersion: 'TLS1_2'
    supportsHttpsTrafficOnly: true
  }
}

resource blobService 'Microsoft.Storage/storageAccounts/blobServices@2025-06-01' = {
  parent: storage
  name: 'default'
}

resource storageContainer 'Microsoft.Storage/storageAccounts/blobServices/containers@2025-06-01' = {
  parent: blobService
  name: storageContainerName
}

// ---- Part 6: Cosmos DB ----

// Serverless: you pay only for each read and write, so a few checks cost less than a cent.
// (The free tier allows only one account per subscription, and it may be in use.)
resource cosmos 'Microsoft.DocumentDB/databaseAccounts@2025-10-15' = {
  name: cosmosName
  location: location
  kind: 'GlobalDocumentDB'
  properties: {
    databaseAccountOfferType: 'Standard'
    locations: [
      {
        locationName: location
        failoverPriority: 0
      }
    ]
    capabilities: [
      {
        name: 'EnableServerless'
      }
    ]
    // true = account keys do not work. Only Entra ID roles work.
    disableLocalAuth: true
  }
}

resource database 'Microsoft.DocumentDB/databaseAccounts/sqlDatabases@2025-10-15' = {
  parent: cosmos
  name: databaseName
  properties: {
    resource: {
      id: databaseName
    }
  }
}

// The SDK cannot make containers with Entra ID sign-in, so Bicep makes them here.
// Both use the partition key "/id", the SDK default.
resource exampleOrdersContainer 'Microsoft.DocumentDB/databaseAccounts/sqlDatabases/containers@2025-10-15' = {
  parent: database
  name: 'example-orders'
  properties: {
    resource: {
      id: 'example-orders'
      partitionKey: {
        paths: [
          '/id'
        ]
        kind: 'Hash'
      }
    }
  }
}

resource auditRecordsContainer 'Microsoft.DocumentDB/databaseAccounts/sqlDatabases/containers@2025-10-15' = {
  parent: database
  name: 'audit-records'
  properties: {
    resource: {
      id: 'audit-records'
      partitionKey: {
        paths: [
          '/id'
        ]
        kind: 'Hash'
      }
    }
  }
}

// ---- Part 7: Key Vault ----

resource keyVault 'Microsoft.KeyVault/vaults@2024-11-01' = {
  name: keyVaultName
  location: location
  properties: {
    tenantId: subscription().tenantId
    sku: {
      family: 'A'
      name: 'standard'
    }
    // Use Azure roles, not the older access policies.
    enableRbacAuthorization: true
    // A deleted vault is kept for 7 days (the shortest time), then removed.
    softDeleteRetentionInDays: 7
  }
}

resource exampleSecret 'Microsoft.KeyVault/vaults/secrets@2024-11-01' = {
  parent: keyVault
  name: exampleSecretName
  properties: {
    value: exampleSecretValue
  }
}

// ---- Part 8: roles for you ----

// Each role is given on one resource only, not on the whole resource group.
// guid() makes a stable name, so a second deploy does not add the role again.

resource developerCanUseFoundry 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: foundry
  name: guid(foundry.id, developerPrincipalId, foundryUserRoleId)
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', foundryUserRoleId)
    principalId: developerPrincipalId
    principalType: 'User'
  }
}

resource developerCanCreateIndexes 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: search
  name: guid(search.id, developerPrincipalId, searchServiceContributorRoleId)
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', searchServiceContributorRoleId)
    principalId: developerPrincipalId
    principalType: 'User'
  }
}

resource developerCanLoadAndSearch 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: search
  name: guid(search.id, developerPrincipalId, searchIndexDataContributorRoleId)
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', searchIndexDataContributorRoleId)
    principalId: developerPrincipalId
    principalType: 'User'
  }
}

resource developerCanUseFiles 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: storage
  name: guid(storage.id, developerPrincipalId, storageBlobDataContributorRoleId)
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', storageBlobDataContributorRoleId)
    principalId: developerPrincipalId
    principalType: 'User'
  }
}

resource developerCanReadSecrets 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: keyVault
  name: guid(keyVault.id, developerPrincipalId, keyVaultSecretsUserRoleId)
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', keyVaultSecretsUserRoleId)
    principalId: developerPrincipalId
    principalType: 'User'
  }
}

// Cosmos DB data roles are given inside the account, not with Azure roles.
resource developerCanUseRecords 'Microsoft.DocumentDB/databaseAccounts/sqlRoleAssignments@2025-10-15' = {
  parent: cosmos
  name: guid(cosmos.id, developerPrincipalId, cosmosDataContributorRoleId)
  properties: {
    roleDefinitionId: '${cosmos.id}/sqlRoleDefinitions/${cosmosDataContributorRoleId}'
    principalId: developerPrincipalId
    scope: cosmos.id
  }
}

// ---- Part 9: the settings for the SDK ----

// Each output has the name of an aicookbook setting. Copy them into environment variables.
// README.md shows a command that prints them all.
output AICOOKBOOK_FOUNDRY_ENDPOINT string = 'https://${foundryName}.services.ai.azure.com'
output AICOOKBOOK_CHAT_DEPLOYMENT string = chatDeploymentName
output AICOOKBOOK_CLAUDE_DEPLOYMENT string = claudeDeploymentName
output AICOOKBOOK_EMBEDDING_DEPLOYMENT string = embeddingDeploymentName
output AICOOKBOOK_DOCUMENTS_ENDPOINT string = 'https://${foundryName}.cognitiveservices.azure.com/'
output AZURE_LANGUAGE_ENDPOINT string = 'https://${foundryName}.cognitiveservices.azure.com/'
output AZURE_CONTENT_SAFETY_ENDPOINT string = 'https://${foundryName}.cognitiveservices.azure.com/'
output AZURE_SEARCH_ENDPOINT string = 'https://${search.name}.search.windows.net'
output AZURE_STORAGE_ACCOUNT_URL string = storage.properties.primaryEndpoints.blob
output AZURE_COSMOS_ENDPOINT string = cosmos.properties.documentEndpoint
output AICOOKBOOK_DATABASE_NAME string = database.name
output AZURE_KEYVAULT_URL string = keyVault.properties.vaultUri

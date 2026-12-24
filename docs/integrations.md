# Integration inventory

REST endpoints are executable definitions with local wire-contract tests, not live account certification. Credentials use operator-provided environment values. APIs may evolve; inspect vendor docs before use. Configure user/tenant-specific base URLs and scopes.

| Service | Operation | Effect | Credential variable | Base variable | Reference |
|---|---|---|---|---|---|
| Airtable | `airtable.create` | write | `AIRTABLE_TOKEN` | `fixed` | [Docs](https://airtable.com/developers/web/api/introduction) |
| Airtable | `airtable.records` | read | `AIRTABLE_TOKEN` | `fixed` | [Docs](https://airtable.com/developers/web/api/introduction) |
| Asana | `asana.create` | write | `ASANA_TOKEN` | `fixed` | [Docs](https://developers.asana.com/reference/rest-api) |
| Asana | `asana.tasks` | read | `ASANA_TOKEN` | `fixed` | [Docs](https://developers.asana.com/reference/rest-api) |
| BigQuery | `bigquery.datasets` | read | `GOOGLE_ACCESS_TOKEN` | `fixed` | [Docs](https://cloud.google.com/bigquery/docs/reference/rest) |
| BigQuery | `bigquery.query` | write | `GOOGLE_ACCESS_TOKEN` | `fixed` | [Docs](https://cloud.google.com/bigquery/docs/reference/rest) |
| Confluence | `confluence.page` | read | `JIRA_BASIC_AUTH` | `JIRA_BASE_URL` | [Docs](https://developer.atlassian.com/cloud/confluence/rest/v2/intro/) |
| Confluence | `confluence.pages` | read | `JIRA_BASIC_AUTH` | `JIRA_BASE_URL` | [Docs](https://developer.atlassian.com/cloud/confluence/rest/v2/intro/) |
| Discord | `discord.messages` | read | `DISCORD_AUTHORIZATION` | `fixed` | [Docs](https://discord.com/developers/docs/intro) |
| Discord | `discord.post` | write | `DISCORD_AUTHORIZATION` | `fixed` | [Docs](https://discord.com/developers/docs/intro) |
| Docker | `docker.containers` | read | `none` | `DOCKER_BASE_URL` | [Docs](https://docs.docker.com/reference/api/engine/) |
| Docker | `docker.inspect` | read | `none` | `DOCKER_BASE_URL` | [Docs](https://docs.docker.com/reference/api/engine/) |
| Dropbox | `dropbox.list` | read | `DROPBOX_TOKEN` | `fixed` | [Docs](https://www.dropbox.com/developers/documentation/http/documentation) |
| Dropbox | `dropbox.metadata` | read | `DROPBOX_TOKEN` | `fixed` | [Docs](https://www.dropbox.com/developers/documentation/http/documentation) |
| Elasticsearch | `elasticsearch.index` | write | `ELASTIC_AUTHORIZATION` | `ELASTIC_BASE_URL` | [Docs](https://www.elastic.co/docs/api/doc/elasticsearch/) |
| Elasticsearch | `elasticsearch.search` | read | `ELASTIC_AUTHORIZATION` | `ELASTIC_BASE_URL` | [Docs](https://www.elastic.co/docs/api/doc/elasticsearch/) |
| GitHub | `github.comment` | write | `GITHUB_TOKEN` | `fixed` | [Docs](https://docs.github.com/en/rest) |
| GitHub | `github.create_issue` | write | `GITHUB_TOKEN` | `fixed` | [Docs](https://docs.github.com/en/rest) |
| GitHub | `github.issues` | read | `GITHUB_TOKEN` | `fixed` | [Docs](https://docs.github.com/en/rest) |
| GitHub | `github.pulls` | read | `GITHUB_TOKEN` | `fixed` | [Docs](https://docs.github.com/en/rest) |
| GitHub | `github.repos` | read | `GITHUB_TOKEN` | `fixed` | [Docs](https://docs.github.com/en/rest) |
| GitLab | `gitlab.create_issue` | write | `GITLAB_TOKEN` | `GITLAB_BASE_URL` | [Docs](https://docs.gitlab.com/api/) |
| GitLab | `gitlab.issues` | read | `GITLAB_TOKEN` | `GITLAB_BASE_URL` | [Docs](https://docs.gitlab.com/api/) |
| GitLab | `gitlab.projects` | read | `GITLAB_TOKEN` | `GITLAB_BASE_URL` | [Docs](https://docs.gitlab.com/api/) |
| Gmail | `gmail.message` | read | `GOOGLE_ACCESS_TOKEN` | `fixed` | [Docs](https://developers.google.com/gmail/api/reference/rest) |
| Gmail | `gmail.messages` | read | `GOOGLE_ACCESS_TOKEN` | `fixed` | [Docs](https://developers.google.com/gmail/api/reference/rest) |
| Gmail | `gmail.send` | write | `GOOGLE_ACCESS_TOKEN` | `fixed` | [Docs](https://developers.google.com/gmail/api/reference/rest) |
| Google Calendar | `googlecalendar.create` | write | `GOOGLE_ACCESS_TOKEN` | `fixed` | [Docs](https://developers.google.com/calendar/api/v3/reference) |
| Google Calendar | `googlecalendar.events` | read | `GOOGLE_ACCESS_TOKEN` | `fixed` | [Docs](https://developers.google.com/calendar/api/v3/reference) |
| Google Drive | `googledrive.file` | read | `GOOGLE_ACCESS_TOKEN` | `fixed` | [Docs](https://developers.google.com/drive/api/reference/rest/v3) |
| Google Drive | `googledrive.files` | read | `GOOGLE_ACCESS_TOKEN` | `fixed` | [Docs](https://developers.google.com/drive/api/reference/rest/v3) |
| Grafana | `grafana.dashboard` | read | `GRAFANA_TOKEN` | `GRAFANA_BASE_URL` | [Docs](https://grafana.com/docs/grafana/latest/developers/http_api/) |
| Grafana | `grafana.dashboards` | read | `GRAFANA_TOKEN` | `GRAFANA_BASE_URL` | [Docs](https://grafana.com/docs/grafana/latest/developers/http_api/) |
| HubSpot | `hubspot.contacts` | read | `HUBSPOT_TOKEN` | `fixed` | [Docs](https://developers.hubspot.com/docs/api/overview) |
| HubSpot | `hubspot.create_contact` | write | `HUBSPOT_TOKEN` | `fixed` | [Docs](https://developers.hubspot.com/docs/api/overview) |
| Jira | `jira.create` | write | `JIRA_BASIC_AUTH` | `JIRA_BASE_URL` | [Docs](https://developer.atlassian.com/cloud/jira/platform/rest/v3/intro/) |
| Jira | `jira.issue` | read | `JIRA_BASIC_AUTH` | `JIRA_BASE_URL` | [Docs](https://developer.atlassian.com/cloud/jira/platform/rest/v3/intro/) |
| Jira | `jira.search` | read | `JIRA_BASIC_AUTH` | `JIRA_BASE_URL` | [Docs](https://developer.atlassian.com/cloud/jira/platform/rest/v3/intro/) |
| Kubernetes | `kubernetes.deployments` | read | `KUBERNETES_TOKEN` | `KUBERNETES_BASE_URL` | [Docs](https://kubernetes.io/docs/reference/using-api/api-overview/) |
| Kubernetes | `kubernetes.pods` | read | `KUBERNETES_TOKEN` | `KUBERNETES_BASE_URL` | [Docs](https://kubernetes.io/docs/reference/using-api/api-overview/) |
| Linear | `linear.graphql` | write | `LINEAR_TOKEN` | `fixed` | [Docs](https://developers.linear.app/docs/graphql/working-with-the-graphql-api) |
| Microsoft Graph | `microsoftgraph.calendar` | read | `MS_GRAPH_TOKEN` | `fixed` | [Docs](https://learn.microsoft.com/graph/api/overview) |
| Microsoft Graph | `microsoftgraph.drive` | read | `MS_GRAPH_TOKEN` | `fixed` | [Docs](https://learn.microsoft.com/graph/api/overview) |
| Microsoft Graph | `microsoftgraph.mail` | read | `MS_GRAPH_TOKEN` | `fixed` | [Docs](https://learn.microsoft.com/graph/api/overview) |
| Microsoft Graph | `microsoftgraph.send_mail` | write | `MS_GRAPH_TOKEN` | `fixed` | [Docs](https://learn.microsoft.com/graph/api/overview) |
| Microsoft Graph | `microsoftgraph.teams` | read | `MS_GRAPH_TOKEN` | `fixed` | [Docs](https://learn.microsoft.com/graph/api/overview) |
| Microsoft Graph | `microsoftgraph.teams_messages` | read | `MS_GRAPH_TOKEN` | `fixed` | [Docs](https://learn.microsoft.com/graph/api/overview) |
| Microsoft Graph | `microsoftgraph.teams_post` | write | `MS_GRAPH_TOKEN` | `fixed` | [Docs](https://learn.microsoft.com/graph/api/overview) |
| Notion | `notion.append` | write | `NOTION_TOKEN` | `fixed` | [Docs](https://developers.notion.com/reference) |
| Notion | `notion.blocks` | read | `NOTION_TOKEN` | `fixed` | [Docs](https://developers.notion.com/reference) |
| Notion | `notion.page` | read | `NOTION_TOKEN` | `fixed` | [Docs](https://developers.notion.com/reference) |
| Notion | `notion.search` | read | `NOTION_TOKEN` | `fixed` | [Docs](https://developers.notion.com/reference) |
| Pinecone | `pinecone.query` | read | `PINECONE_API_KEY` | `PINECONE_INDEX_URL` | [Docs](https://docs.pinecone.io/reference/api/introduction) |
| Pinecone | `pinecone.upsert` | write | `PINECONE_API_KEY` | `PINECONE_INDEX_URL` | [Docs](https://docs.pinecone.io/reference/api/introduction) |
| Prometheus | `prometheus.query` | read | `none` | `PROMETHEUS_BASE_URL` | [Docs](https://prometheus.io/docs/prometheus/latest/querying/api/) |
| Prometheus | `prometheus.range` | read | `none` | `PROMETHEUS_BASE_URL` | [Docs](https://prometheus.io/docs/prometheus/latest/querying/api/) |
| Qdrant | `qdrant.collections` | read | `QDRANT_API_KEY` | `QDRANT_BASE_URL` | [Docs](https://api.qdrant.tech/api-reference) |
| Qdrant | `qdrant.query` | read | `QDRANT_API_KEY` | `QDRANT_BASE_URL` | [Docs](https://api.qdrant.tech/api-reference) |
| Qdrant | `qdrant.upsert` | write | `QDRANT_API_KEY` | `QDRANT_BASE_URL` | [Docs](https://api.qdrant.tech/api-reference) |
| Salesforce | `salesforce.create` | write | `SALESFORCE_TOKEN` | `SALESFORCE_BASE_URL` | [Docs](https://developer.salesforce.com/docs/atlas.en-us.api_rest.meta/api_rest/) |
| Salesforce | `salesforce.query` | read | `SALESFORCE_TOKEN` | `SALESFORCE_BASE_URL` | [Docs](https://developer.salesforce.com/docs/atlas.en-us.api_rest.meta/api_rest/) |
| Salesforce | `salesforce.record` | read | `SALESFORCE_TOKEN` | `SALESFORCE_BASE_URL` | [Docs](https://developer.salesforce.com/docs/atlas.en-us.api_rest.meta/api_rest/) |
| Slack | `slack.channels` | read | `SLACK_TOKEN` | `fixed` | [Docs](https://api.slack.com/methods) |
| Slack | `slack.history` | read | `SLACK_TOKEN` | `fixed` | [Docs](https://api.slack.com/methods) |
| Slack | `slack.post` | write | `SLACK_TOKEN` | `fixed` | [Docs](https://api.slack.com/methods) |
| Snowflake | `snowflake.statement` | write | `SNOWFLAKE_TOKEN` | `SNOWFLAKE_BASE_URL` | [Docs](https://docs.snowflake.com/en/developer-guide/sql-api/index) |
| Snowflake | `snowflake.status` | read | `SNOWFLAKE_TOKEN` | `SNOWFLAKE_BASE_URL` | [Docs](https://docs.snowflake.com/en/developer-guide/sql-api/index) |
| Weaviate | `weaviate.create` | write | `WEAVIATE_TOKEN` | `WEAVIATE_BASE_URL` | [Docs](https://docs.weaviate.io/weaviate/api/rest) |
| Weaviate | `weaviate.graphql` | read | `WEAVIATE_TOKEN` | `WEAVIATE_BASE_URL` | [Docs](https://docs.weaviate.io/weaviate/api/rest) |
| Weaviate | `weaviate.objects` | read | `WEAVIATE_TOKEN` | `WEAVIATE_BASE_URL` | [Docs](https://docs.weaviate.io/weaviate/api/rest) |
| WhatsApp | `whatsapp.phone` | read | `WHATSAPP_TOKEN` | `fixed` | [Docs](https://developers.facebook.com/docs/whatsapp/cloud-api) |
| WhatsApp | `whatsapp.send` | write | `WHATSAPP_TOKEN` | `fixed` | [Docs](https://developers.facebook.com/docs/whatsapp/cloud-api) |

## Models

| Provider | Protocol | Key/config variable |
|---|---|---|
| openai | openai | `OPENAI_API_KEY`  |
| azure | openai | `AZURE_OPENAI_API_KEY` AZURE_OPENAI_BASE_URL |
| anthropic | anthropic | `ANTHROPIC_API_KEY`  |
| gemini | gemini | `GEMINI_API_KEY`  |
| ollama | openai | `none` OLLAMA_BASE_URL |
| vllm | openai | `VLLM_API_KEY` VLLM_BASE_URL |
| groq | openai | `GROQ_API_KEY`  |
| openrouter | openai | `OPENROUTER_API_KEY`  |
| together | openai | `TOGETHER_API_KEY`  |
| mistral | openai | `MISTRAL_API_KEY`  |
| deepseek | openai | `DEEPSEEK_API_KEY`  |
| fireworks | openai | `FIREWORKS_API_KEY`  |
| bedrock | bedrock | `AWS_DEFAULT_REGION`  |

## Optional SDK and framework bridges

PostgreSQL, Redis, Neo4j, AWS S3 (list/read), Chroma, Telegram and Temporal are optional SDK integrations. Configure environment variables listed in sdk_integrations.py and install the associated extras. SDK calls are untested against real services. Framework bridge fixtures cover LangGraph, CrewAI, OpenAI Agents SDK, AutoGen and Google ADK; external packages are not bundled.

Discord and Elasticsearch credentials use the complete raw Authorization value (e.g. Bot token or ApiKey token). Jira requires user:API_TOKEN encoded by the runtime into Basic authorization. Salesforce, Snowflake and many Google/Microsoft operations require valid bearer access tokens; automatic refresh is not implemented. Notion is pinned to its 2022-06-28 API version. Docker API should only connect to an explicitly secured local endpoint. Qdrant/Pinecone API keys are supplied through their key headers.

All integrations default to disabled. Read and write policies are declared per operation, but this is not a substitute for scoped vendor credentials. Additional custom endpoints are available through manifest/OpenAPI support.

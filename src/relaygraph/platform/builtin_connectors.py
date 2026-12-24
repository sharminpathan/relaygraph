"""Built-in REST operations. Each action has a fixed endpoint and declared effect."""
from .catalog import Operation

def operations():
    output=[]
    def add(service,category,base,env,source,ops,*,auth="bearer",base_env="",headers=None,allow_local=False):
        prefix=service.lower().replace(" ","").replace("-","")
        for name,method,path,query,body,effect,description in ops:
            output.append(Operation(f"{prefix}.{name}",service,category,description,method,path,base,env,auth,
                                    base_env,query=tuple(query.split()) if query else (),headers=headers or {},
                                    effect=effect,body=body,source=source,allow_local=allow_local))
    add("GitHub","Development","https://api.github.com","GITHUB_TOKEN","https://docs.github.com/en/rest",[
        ("repos","GET","/user/repos","per_page page sort",False,"read","List accessible repositories"),
        ("issues","GET","/repos/{owner}/{repo}/issues","state per_page page labels",False,"read","List repository issues"),
        ("pulls","GET","/repos/{owner}/{repo}/pulls","state per_page page",False,"read","List pull requests"),
        ("create_issue","POST","/repos/{owner}/{repo}/issues","",True,"write","Create issue"),
        ("comment","POST","/repos/{owner}/{repo}/issues/{number}/comments","",True,"write","Comment on issue")],
        headers={"Accept":"application/vnd.github+json","User-Agent":"RelayGraph"})
    add("GitLab","Development","https://gitlab.com/api/v4","GITLAB_TOKEN","https://docs.gitlab.com/api/",[
        ("projects","GET","/projects","membership search per_page page",False,"read","List projects"),
        ("issues","GET","/projects/{project}/issues","state per_page page",False,"read","List project issues"),
        ("create_issue","POST","/projects/{project}/issues","",True,"write","Create issue")],base_env="GITLAB_BASE_URL")
    add("Slack","Communication","https://slack.com/api","SLACK_TOKEN","https://api.slack.com/methods",[
        ("channels","GET","/conversations.list","limit cursor types",False,"read","List channels"),
        ("history","GET","/conversations.history","channel limit cursor",False,"read","Read conversation history"),
        ("post","POST","/chat.postMessage","",True,"write","Post message")])
    add("Discord","Communication","https://discord.com/api/v10","DISCORD_AUTHORIZATION","https://discord.com/developers/docs/intro",[
        ("messages","GET","/channels/{channel}/messages","limit before after",False,"read","List messages"),
        ("post","POST","/channels/{channel}/messages","",True,"write","Send message")],auth="none")
    add("WhatsApp","Communication","https://graph.facebook.com/v21.0","WHATSAPP_TOKEN","https://developers.facebook.com/docs/whatsapp/cloud-api",[
        ("phone","GET","/{phone}","fields",False,"read","Get registered phone metadata"),
        ("send","POST","/{phone}/messages","",True,"write","Send WhatsApp message")])
    add("Microsoft Graph","Productivity","https://graph.microsoft.com/v1.0","MS_GRAPH_TOKEN","https://learn.microsoft.com/graph/api/overview",[
        ("mail","GET","/me/messages","$top $select $filter",False,"read","List mailbox messages"),
        ("calendar","GET","/me/events","$top $select",False,"read","List calendar events"),
        ("send_mail","POST","/me/sendMail","",True,"write","Send email"),
        ("teams","GET","/me/joinedTeams","",False,"read","List joined Teams"),
        ("teams_messages","GET","/teams/{team}/channels/{channel}/messages","$top",False,"read","Read Teams messages"),
        ("teams_post","POST","/teams/{team}/channels/{channel}/messages","",True,"write","Send Teams channel message"),
        ("drive","GET","/me/drive/root/children","$top",False,"read","List OneDrive files")])
    add("Gmail","Productivity","https://gmail.googleapis.com/gmail/v1","GOOGLE_ACCESS_TOKEN","https://developers.google.com/gmail/api/reference/rest",[
        ("messages","GET","/users/me/messages","q maxResults pageToken",False,"read","Search mail"),
        ("message","GET","/users/me/messages/{message}","format",False,"read","Read message"),
        ("send","POST","/users/me/messages/send","",True,"write","Send base64url RFC 822 email")])
    add("Google Drive","Productivity","https://www.googleapis.com/drive/v3","GOOGLE_ACCESS_TOKEN","https://developers.google.com/drive/api/reference/rest/v3",[
        ("files","GET","/files","q fields pageSize pageToken",False,"read","List files"),
        ("file","GET","/files/{file}","fields",False,"read","Get file metadata")])
    add("Google Calendar","Productivity","https://www.googleapis.com/calendar/v3","GOOGLE_ACCESS_TOKEN","https://developers.google.com/calendar/api/v3/reference",[
        ("events","GET","/calendars/{calendar}/events","timeMin timeMax maxResults pageToken",False,"read","List calendar events"),
        ("create","POST","/calendars/{calendar}/events","",True,"write","Create calendar event")])
    add("Notion","Productivity","https://api.notion.com/v1","NOTION_TOKEN","https://developers.notion.com/reference",[
        ("search","POST","/search","",True,"read","Search pages"),
        ("page","GET","/pages/{page}","",False,"read","Get page"),
        ("blocks","GET","/blocks/{block}/children","page_size start_cursor",False,"read","List child blocks"),
        ("append","PATCH","/blocks/{block}/children","",True,"write","Append blocks")],headers={"Notion-Version":"2022-06-28"})
    add("Jira","Productivity","","JIRA_BASIC_AUTH","https://developer.atlassian.com/cloud/jira/platform/rest/v3/intro/",[
        ("issue","GET","/rest/api/3/issue/{issue}","fields",False,"read","Get issue"),
        ("search","POST","/rest/api/3/search/jql","",True,"read","Search issues with JQL"),
        ("create","POST","/rest/api/3/issue","",True,"write","Create issue")],auth="basic",base_env="JIRA_BASE_URL")
    add("Confluence","Productivity","","JIRA_BASIC_AUTH","https://developer.atlassian.com/cloud/confluence/rest/v2/intro/",[
        ("pages","GET","/wiki/api/v2/pages","limit cursor title",False,"read","List pages"),
        ("page","GET","/wiki/api/v2/pages/{page}","body-format",False,"read","Get page")],auth="basic",base_env="JIRA_BASE_URL")
    add("Salesforce","Productivity","","SALESFORCE_TOKEN","https://developer.salesforce.com/docs/atlas.en-us.api_rest.meta/api_rest/",[
        ("query","GET","/services/data/v61.0/query","q",False,"read","Run SOQL query"),
        ("record","GET","/services/data/v61.0/sobjects/{object}/{record}","fields",False,"read","Get object record"),
        ("create","POST","/services/data/v61.0/sobjects/{object}","",True,"write","Create record")],base_env="SALESFORCE_BASE_URL")
    add("HubSpot","Productivity","https://api.hubapi.com","HUBSPOT_TOKEN","https://developers.hubspot.com/docs/api/overview",[
        ("contacts","GET","/crm/v3/objects/contacts","limit after properties",False,"read","List contacts"),
        ("create_contact","POST","/crm/v3/objects/contacts","",True,"write","Create contact")])
    add("Airtable","Productivity","https://api.airtable.com/v0","AIRTABLE_TOKEN","https://airtable.com/developers/web/api/introduction",[
        ("records","GET","/{base}/{table}","maxRecords pageSize offset filterByFormula",False,"read","List table records"),
        ("create","POST","/{base}/{table}","",True,"write","Create records")])
    add("Asana","Productivity","https://app.asana.com/api/1.0","ASANA_TOKEN","https://developers.asana.com/reference/rest-api",[
        ("tasks","GET","/projects/{project}/tasks","limit offset opt_fields",False,"read","List project tasks"),
        ("create","POST","/tasks","",True,"write","Create task")])
    add("Linear","Productivity","https://api.linear.app","LINEAR_TOKEN","https://developers.linear.app/docs/graphql/working-with-the-graphql-api",[
        ("graphql","POST","/graphql","",True,"write","Execute GraphQL (approval required because queries can mutate)")])
    add("Dropbox","Productivity","https://api.dropboxapi.com/2","DROPBOX_TOKEN","https://www.dropbox.com/developers/documentation/http/documentation",[
        ("list","POST","/files/list_folder","",True,"read","List folder"),
        ("metadata","POST","/files/get_metadata","",True,"read","Get metadata")])
    add("Qdrant","Retrieval","","QDRANT_API_KEY","https://api.qdrant.tech/api-reference",[
        ("collections","GET","/collections","",False,"read","List vector collections"),
        ("query","POST","/collections/{collection}/points/query","",True,"read","Vector search"),
        ("upsert","PUT","/collections/{collection}/points","wait",True,"write","Upsert vectors")],
        auth="header",base_env="QDRANT_BASE_URL",allow_local=True)
    add("Pinecone","Retrieval","","PINECONE_API_KEY","https://docs.pinecone.io/reference/api/introduction",[
        ("query","POST","/query","",True,"read","Query index"),
        ("upsert","POST","/vectors/upsert","",True,"write","Upsert vectors")],auth="header",base_env="PINECONE_INDEX_URL")
    add("Weaviate","Retrieval","","WEAVIATE_TOKEN","https://docs.weaviate.io/weaviate/api/rest",[
        ("objects","GET","/v1/objects","class limit after",False,"read","List objects"),
        ("graphql","POST","/v1/graphql","",True,"read","Query GraphQL"),
        ("create","POST","/v1/objects","",True,"write","Create object")],base_env="WEAVIATE_BASE_URL",allow_local=True)
    add("Elasticsearch","Data","","ELASTIC_AUTHORIZATION","https://www.elastic.co/docs/api/doc/elasticsearch/",[
        ("search","POST","/{index}/_search","",True,"read","Search documents"),
        ("index","POST","/{index}/_doc","",True,"write","Index document")],auth="none",base_env="ELASTIC_BASE_URL",allow_local=True)
    add("BigQuery","Data","https://bigquery.googleapis.com/bigquery/v2","GOOGLE_ACCESS_TOKEN","https://cloud.google.com/bigquery/docs/reference/rest",[
        ("datasets","GET","/projects/{project}/datasets","maxResults pageToken",False,"read","List datasets"),
        ("query","POST","/projects/{project}/queries","",True,"write","Submit SQL (approval required)")])
    add("Snowflake","Data","","SNOWFLAKE_TOKEN","https://docs.snowflake.com/en/developer-guide/sql-api/index",[
        ("statement","POST","/api/v2/statements","async",True,"write","Submit SQL statement"),
        ("status","GET","/api/v2/statements/{handle}","partition",False,"read","Read statement status")],base_env="SNOWFLAKE_BASE_URL")
    add("Grafana","Observability","","GRAFANA_TOKEN","https://grafana.com/docs/grafana/latest/developers/http_api/",[
        ("dashboards","GET","/api/search","query limit page",False,"read","Search dashboards"),
        ("dashboard","GET","/api/dashboards/uid/{uid}","",False,"read","Get dashboard")],base_env="GRAFANA_BASE_URL",allow_local=True)
    add("Prometheus","Observability","","","https://prometheus.io/docs/prometheus/latest/querying/api/",[
        ("query","GET","/api/v1/query","query time",False,"read","Instant PromQL query"),
        ("range","GET","/api/v1/query_range","query start end step",False,"read","Range PromQL query")],base_env="PROMETHEUS_BASE_URL",allow_local=True)
    add("Kubernetes","Infrastructure","","KUBERNETES_TOKEN","https://kubernetes.io/docs/reference/using-api/api-overview/",[
        ("pods","GET","/api/v1/namespaces/{namespace}/pods","labelSelector limit continue",False,"read","List namespace pods"),
        ("deployments","GET","/apis/apps/v1/namespaces/{namespace}/deployments","labelSelector limit",False,"read","List deployments")],base_env="KUBERNETES_BASE_URL")
    add("Docker","Infrastructure","","","https://docs.docker.com/reference/api/engine/",[
        ("containers","GET","/containers/json","all limit",False,"read","List containers"),
        ("inspect","GET","/containers/{container}/json","",False,"read","Inspect container")],base_env="DOCKER_BASE_URL",allow_local=True)
    # Replace raw authorization entries with an explicit scheme. No tokens appear in manifests or API output.
    from dataclasses import replace
    return [replace(o,auth_kind="raw") if o.auth_env.endswith("_AUTHORIZATION") else o for o in output]

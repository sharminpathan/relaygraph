from relaygraph.sdk import Client
client=Client()
template=client.templates()["evidence-pipeline"]
job=client.submit_workflow(template["workflow"],template["inputs"])
result=client.wait(job)
print(result["status"],result["tasks"])

from dotenv import load_dotenv
import os

from azure.core.credentials import AzureKeyCredential

load_dotenv()

AZURE_SEARCH_ENDPOINT = os.environ["AZURE_SEARCH_SERVICE_ENDPOINT"]
AZURE_SEARCH_KEY = os.environ["AZURE_SEARCH_ADMIN_KEY"]

AZURE_OPENAI_ENDPOINT = os.environ["AZURE_OPENAI_ENDPOINT"]
AZURE_OPENAI_KEY = os.environ["AZURE_OPENAI_KEY"]
AZURE_OPENAI_EMBEDDING_DEPLOYMENT = os.environ["AZURE_OPENAI_EMBEDDING_DEPLOYMENT"]

BLOB_CONNECTION_STRING = os.environ["connection_string"]
BLOB_CONTAINER = os.environ["container_name"]

credential = AzureKeyCredential(AZURE_SEARCH_KEY)


from azure.search.documents import SearchClient

def get_search_client(index_name):
    return SearchClient(
        endpoint=AZURE_SEARCH_ENDPOINT,
        index_name=index_name,
        credential=credential
    )

from openai import AzureOpenAI

openai_client = AzureOpenAI(
    api_key=AZURE_OPENAI_KEY,
    azure_endpoint=AZURE_OPENAI_ENDPOINT,
    api_version="2024-02-01"
)

def generate_embedding(text):

    response = openai_client.embeddings.create(
        input=text,
        model=AZURE_OPENAI_EMBEDDING_DEPLOYMENT
    )

    return response.data[0].embedding

from azure.search.documents.models import VectorizedQuery

def search_documents(query, index_name):

    client = get_search_client(index_name)
    vector = generate_embedding(query)

    results = client.search(
        search_text=query,
        vector_queries=[
            VectorizedQuery(
                vector=vector,
                k_nearest_neighbors=10,
                fields="vector"
            )
        ],
        select=["id","parent_id","chunk","area","date","category","symbol","title"],
        top=10,
        #query_type="semantic",
        #semantic_configuration_name="semantic_tester",
        #query_caption="extractive",
        #query_answer="extractive",
        #query_language="en-us"
    )
    
    return [dict(r) for r in results]

def answer_query(question, index_name):

    results = search_documents(question, index_name)

    context_blocks = []

    system_prompt = f"""
        Personality: {{
            You are a United Nations specialist. You have analyzed multiple sessions of the UN and understand about diverse topics.
            You are given some chunks of documents from one or multiple sessions of the UN.
            Use the information you are given to answer the question. 
            Be concise and precise in your answer, and only use the provided information.
            You should answer the question in the simplest way possible, as if you were explaining it to someone who could be iliterate.
            If some information is in caps lock, you should make it lower caps.
        }}
        Important:{{
            You should always return all the title, parent_id as document name and date from the Documents_Information fields. /
            If the user specified anything other field, include it.
            You should incorporate the metadata as a part of the answer.
            The content field should only be used to help you answer the question, but not be included in the final answer.
            Just use the PDFs name, not the whole path. EX: folderx_g9123.pdf is wrong, you should just return g9123.pdf.
            Do not make up information that is not included in the provided context. If you don't know the answer, say you don't know.
        }}
        Example:{{
            User_Question: 
            Is there a session about any Hydraulic fracturing? If yes, when was the meeting held? Whats the category of it?

            Expected answer: 
            Yes one meeting talked about Hydraulic fracturing. That session was held at September 19th 2011.
            The category is NGO and it discusses the human rights implications of hydraulic fracturing (“fracking”) for natural gas extraction. /
            It highlights concerns about the contamination of drinking water, environmental damage, and health risks to communities /
            exposed to toxic chemicals used in drilling. The statement argues that the rapid expansion of fracking in the United States /
            and other regions threatens the human right to safe water and sanitation, often prioritizing corporate interests over community /
            well-being. It calls for stronger regulation and recommends banning fracking globally in favor of renewable energy and sustainable /
            alternatives.

            Metadata:
            Title: Promotion and Protection of all Human Rights, Civil, Political, Economic, Social and Cultural Rights, including the /
            right to Development : Written statement / Submitted by Unanima International
            Document Name: G1116072.pdf
            Date: September 19th, 2011

        }}
    """

    for r in results:
        context_blocks.append(
f"""
Documents_Information: {{
    ID: {r['id']}
    Parent_ID: {r['parent_id']}
    Area: {r['area']}
    Date: {r['date']}
    Category: {r['category']}
    Symbol: {r['symbol']}
    Title: {r['title']}

    Content:
    {r['chunk']}
}}
"""
)

    context = "\n\n".join(context_blocks)

    response = openai_client.chat.completions.create(
        model="gpt-5-chat",
        temperature=0,
        messages=[
            {"role": "system", "content": f"System_Prompt:\n{system_prompt}\n\n Context:\n{context}"},
            {"role": "user", "content": f"User_Question:{question}"}
        ]
    )

    return response.choices[0].message.content

question1 = "When was the meeting that talked about Cambodia held? Can you give me the name of the document. What was the meeting about?" #G0712864
question2 = "What are the criticisms of using traditional values in human rights policy?" #G1414966
question3 = "How does hydraulic fracturing impact the human right to water?" #G1116072
question4 = "Why is human rights education important for persons with disabilities?" #G1111351
question5 = "What human rights issues have been raised in Haiti after the 2010 earthquake?" #G1111213
question6 = "What are the main human rights issues related to housing in Indonesia?" #G0712906
question7 = "Why was the ICC indictment of Sudan’s president considered a threat to peace in Darfur?" #G0712864

from IPython.display import display, Markdown
import time

indexes = [
    "recursive-800-chunks",
    "recursive-1600-chunks",
    "recursive-3200-chunks"
]

for idx in indexes:
    print(f"\n==============================")
    print(f"TESTING INDEX: {idx}")
    print(f"==============================")

    start = time.time()

    answer = answer_query(question1, idx)

    duration = time.time() - start

    print(f"\nTime: {duration:.2f}s\n")
    display(Markdown(f"### {idx}\n{answer}"))
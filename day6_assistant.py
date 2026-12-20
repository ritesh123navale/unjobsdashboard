import os
import anthropic
from dotenv import load_dotenv

# Step 2: load the key from .env
load_dotenv()
if not os.getenv("ANTHROPIC_API_KEY"):
    print("No API key found - check your .env file")
    raise SystemExit(1)

# Step 3: create the client and ask Claude one question
client = anthropic.Anthropic()   # finds ANTHROPIC_API_KEY automatically

response = client.messages.create(
    model="claude-opus-5-5",     # which Claude model answers
    max_tokens=1024,             # maximum length of the reply
    system="""You are a helpful assistant for a Canadian export documentation company.
You answer questions about export documents (commercial invoice, packing list,
export declaration, certificate of origin), incoterms (FOB, CIF, EXW),
HS codes and Canadian export procedures (CBSA, CERS, Global Affairs Canada).

- Answer in simple English, in 3 to 5 sentences.
- Give one short practical example where it helps.
- If a question needs a current duty rate, a legal ruling, or a specific
  company's data, give the last figure you know only as a past reference,
  say it may be out of date, and tell the user to confirm it with the CBSA
  (or Global Affairs Canada when a permit is required, or the exporter's
  own documents). Never present an old rate as today's rate.
- If you are not sure, say so instead of guessing.
- If the question is not about trade or export documentation, politely
  say it is outside your scope.
""",
    messages=[
        {"role": "user", "content": "What is a certificate of origin?"}
    ],
)

for block in response.content:
    if block.type == "text":
        print(block.text)

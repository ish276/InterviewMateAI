
import os
from dotenv import load_dotenv
from google import genai

load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")

if not api_key:
    print("Error: Gemini API key not found in .env file!")

else:
    try:
        client = genai.Client(api_key=api_key)

        response = client.interactions.create(
            model="gemini-3.5-flash-lite",
            input="Say Hello! I am InterviewMate AI.",
            store=False
        )

        print("Gemini Connected Successfully!")
        print("AI Response:", response.output_text)

    except Exception as e:
        print("Gemini Connection Error:", e)

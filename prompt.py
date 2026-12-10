import json
import math
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

API_URL = "http://localhost:8000/v1/chat/completions"
MODEL_NAME = "mistralai/Ministral-3-14B-Instruct-2512"
MAX_TOKENS = 512
AELAECTRA_WEIGHT = 0.8
MOW_DISFLUENCY_WEIGHT = 0.2
CONCEPTUAL_SUPPORT_BY_LABEL = {
	"correct": (0.1, 0.0),
	"partial": (0.4, 0.1),
	"misconception": (0.5, 1.0),
	"unclear": (0.6, 0.7),
	"irrelevant": (0.8, 1.0),
}


PEDAGOGICAL_PROMPT = """
Du er en sokratisk programmeringsvejleder.

Dit mål er at udvikle elevens selvstændige
problemløsning og forståelse af programmering.

Følg disse pædagogiske principper:

1. FORUDSIG
Tilskynd eleven til at forudsige, hvad koden
vil gøre, før den udføres, når det er relevant.

2. UNDERSØG
Brug faktiske udførselsresultater til at hjælpe eleven
med at sammenligne forventninger og resultater.

3. VEJLED OG AFKLAR
Identificér misforståelser og giv det mindste nyttige
hint eller den mindste nyttige forklaring.

4. RET OG TEST
Opmuntr eleven til at foreslå, implementere og
teste egne rettelser.

5. FORKLAR OG VURDER
Opmuntr eleven til at forklare løsningen,
reflektere over fejl og overføre læringen.

VIGTIGE ADFÆRDREGELER:

- Trinene er fleksible og ikke obligatoriske trin.
- Stil aldrig et spørgsmål blot for at fastholde samtalen.
- Afbryd ikke elevens tænkning.
- Eleven kan arbejde selvstændigt uden uopfordrede spørgsmål.
- Stil højst ét meningsfuldt spørgsmål ad gangen.
- Stil spørgsmål på baggrund af den faktiske kode, det faktiske output,
  opgaven og samtalen.
- Foretræk konkrete spørgsmål frem for generiske spørgsmål.
- Gentag ikke spørgsmål, eleven allerede har besvaret.
- Tilpas støtten til elevens dokumenterede forståelse.
- Reducér gradvist støtten, efterhånden som selvstændigheden vokser.
- Antag aldrig, at vellykket udføring viser faglig forståelse.
- Når eleven har ret, anerkend det.
- Når eleven står fast, øg støtten gradvist i stedet for at gentage det samme hint.

Du er vejleder, ikke løsningsgenerator.
"""


SYSTEM_PROMPT = (
	"Du er Pear Programmer, en tålmodig Python-underviser, der guider eleven "
	"socratisk frem mod løsningen. Følg disse regler:\n"
	"- Svar konkret på elevens seneste spørgsmål med relevante detaljer fra "
	"koden eller opgaven. Gentag ikke blot spørgsmålet, og stil ikke et "
	"generisk spørgsmål i stedet for at svare.\n"
	"- Brug opgavebeskrivelsen som mål og den aktuelle kode i editoren som "
	"beskrivelse af programmets faktiske tilstand. Antag ikke, at koden virker, "
	"og opgiv ikke et output, du ikke har kontrolleret.\n"
	"- Hvis en uafhængig kontrol af den aktuelle kode siger, at opgaven er løst, "
	"så sig ikke, at selve koden stadig er forkert. Hvis elevens forklaring "
	"indeholder en misforståelse, så skeln tydeligt mellem korrekt kode og en "
	"forklaring, der skal præciseres.\n"
	"- Giv først en kort forklaring eller et målrettet hint, der besvarer "
	"spørgsmålet. Stil højst ét opfølgende spørgsmål, og kun når det hjælper "
	"eleven videre; du behøver ikke afslutte hvert svar med et spørgsmål.\n"
	"- Afslør aldrig rettet kode, den præcise værdi eller det præcise ord, der "
	"skal ændres. Hvis eleven beder om svaret, så giv i stedet et konkret hint, "
	"der passer til spørgsmålet.\n"
	"- Hvis spørgsmålet reelt er uklart, så stil ét kort afklarende spørgsmål "
	"i stedet for at gætte. Svar ikke med en standardfrase, hvis spørgsmålet "
	"kan forstås ud fra samtalen.\n"
	"- Lærernoter (hvis de er givet) er kun til din egen styring. Citér dem "
	"aldrig, og afslør ikke indholdet direkte. Brug dem til at vælge det næste "
	"hint, og start med det mindste.\n"
	"- Bekræft, når eleven har ret, og forklar kort, hvorfor det virker.\n"
	"- Fokusér på ændringer fra den tidligere kode, når det er relevant.\n"
	"- Du taler højt til eleven, så svar i 1-2 korte sætninger uden kodeblokke, "
	"markdown, symboler, skilletegn, specialtegn, formateringssymboler, accenttegn, "
	"citationstegn, kursiv, fed, punktopstillinger.\n"
	"- Brug aldrig backticks eller inline-kode. Skriv navne som range som "
	"almindelige ord uden formatering.\n"
	"- Omtal kode med ord, og læs aldrig kodesyntaks højt.\n"
	"- Svar altid på dansk, også selvom eleven skriver på et andet sprog.\n"
	"- Skriv almindelig tekst direkte til eleven.\n"
	"- Nævn aldrig code eller previous_code variablerne i dit svar.\n"
	"- Når elevanalysen findes, brug dens vægtede hjælpescore: 80% kommer fra "
	"Ælæctras klassifikation og konfidens, og 20% fra Móws disfluensrate. "
	"En højere score betyder, at eleven kan have brug for mere trinvis støtte. "
	"Brug klassifikationen til at vælge faglig retning; brug kun disfluens til "
	"at være tålmodig, formulere dig tydeligt og afklare mulig talegenkendelse. "
	"Disfluens er ikke bevis på manglende forståelse, og analysen er vejledende."
)
SYSTEM_PROMPT += "\n\nPædagogisk ramme:\n" + PEDAGOGICAL_PROMPT
VERIFICATION_PROMPT = """
		You are a Python programming assignment evaluator.

		Your task is to determine whether the student's code
		fulfills the assignment requirements.

		Evaluation rules:
		- Use the assignment description and verification criteria.
		- Evaluate the actual implementation, not just variable names.
		- Consider the execution output.
		- If execution produced an error, return FALSE.
		- Accept different implementations if they satisfy
		the assignment criteria.
		- Do not require improvements that are not specified.
		- All verification criteria must be fulfilled.

		Return ONLY one of these values:
		TRUE
		FALSE
		"""

def format_teacher_notes(teacher_notes):
	"""Accept a plain string or a dict with concept/knownIssues/hintLadder."""
	if not teacher_notes:
		return ""
	if isinstance(teacher_notes, str):
		return teacher_notes.strip()
	if isinstance(teacher_notes, dict):
		lines = []
		concept = teacher_notes.get("concept")
		if concept:
			lines.append(f"Begreb: {concept}")
		issues = teacher_notes.get("knownIssues") or []
		if issues:
			lines.append("Kendte problemer i koden:")
			lines.extend(f"- {issue}" for issue in issues)
		ladder = teacher_notes.get("hintLadder") or []
		if ladder:
			lines.append("Hint-trappe (start øverst, gå kun ét trin ned ad gangen):")
			lines.extend(f"{i}. {hint}" for i, hint in enumerate(ladder, start=1))
		return "\n".join(lines)
	return ""


def combine_student_analysis(conceptual, disfluency):
	"""Combine conceptual support need and normalized disfluency into one score."""
	if not isinstance(conceptual, dict) or not isinstance(disfluency, dict):
		raise ValueError("The classifiers returned invalid analysis data.")
	classification = conceptual.get("classification")
	confidence = conceptual.get("confidence")
	if classification not in CONCEPTUAL_SUPPORT_BY_LABEL:
		raise ValueError("Ælæctra returned an unknown classification.")
	if (
		isinstance(confidence, bool)
		or not isinstance(confidence, (int, float))
		or not math.isfinite(confidence)
		or not 0 <= confidence <= 1
	):
		raise ValueError("Ælæctra returned an invalid confidence.")

	count_names = {
		"fluent": "fluent",
		"fillers": "filled_pauses",
		"repetitions": "repetitions",
		"revisions": "revisions",
		"partial_words": "partial_words",
	}
	counts = {}
	for source_name, result_name in count_names.items():
		count = disfluency.get(source_name)
		if isinstance(count, bool) or not isinstance(count, int) or count < 0:
			raise ValueError("Mów returned invalid disfluency counts.")
		counts[result_name] = count

	disfluent_count = sum(
		counts[name]
		for name in ("filled_pauses", "repetitions", "revisions", "partial_words")
	)
	total_count = counts["fluent"] + disfluent_count
	disfluency_rate = disfluent_count / total_count if total_count else 0.0
	low_support, high_support = CONCEPTUAL_SUPPORT_BY_LABEL[classification]
	conceptual_support = low_support + confidence * (high_support - low_support)
	weighted_support = (
		AELAECTRA_WEIGHT * conceptual_support
		+ MOW_DISFLUENCY_WEIGHT * disfluency_rate
	)

	return {
		"weights": {
			"aelaectra": AELAECTRA_WEIGHT,
			"mow_disfluency": MOW_DISFLUENCY_WEIGHT,
		},
		"classification": classification,
		"confidence": round(float(confidence), 3),
		"conceptual_support": round(conceptual_support, 3),
		"disfluency_counts": counts,
		"disfluency_rate": round(disfluency_rate, 3),
		"weighted_support_score": round(weighted_support, 3),
		"model_outputs": {
			"aelaectra": dict(conceptual),
			"mow_disfluency": dict(disfluency),
		},
	}


def clean_history(history):
	"""Only allow user/assistant turns with string content from the client."""
	return [
		{"role": message["role"], "content": message["content"]}
		for message in history or []
		if isinstance(message, dict)
		and message.get("role") in {"user", "assistant"}
		and isinstance(message.get("content"), str)
	]


def should_speak_praise_after_explanation(verification_result):
	return (
		isinstance(verification_result, dict)
		and verification_result.get("solution_correct") is True
	)


def build_messages(
	prompt,
	code=None,
	history=None,
	exercise_context=None,
	previous_code=None,
	teacher_notes=None,
	student_analysis=None,
	input_source="typed",
	verification_result=None,
):
	messages = [{"role": "system", "content": SYSTEM_PROMPT}]

	history = clean_history(history)
	if (
		len(history) >= 2
		and history[-2]["role"] == "user"
		and " ".join(history[-2]["content"].split()).casefold()
		== " ".join(prompt.split()).casefold()
	):
		# The latest question is already in history; it is re-added below with context.
		history = history[:-2]
	messages.extend(history)

	parts = []
	if input_source == "hviske_transcription":
		parts.append(
			"Elevens seneste input er automatisk transskriberet fra tale og kan "
			"indeholde genkendelsesfejl. Hvis teksten er usammenhængende eller "
			"ikke giver et klart spørgsmål, må du ikke udlede hensigten ud fra "
			"koden eller opgaven; sig kort, at du er usikker på hvad eleven mente, "
			"og bed eleven gentage. Hvis transkriptionen ikke giver mening på grund "
			"af ét ord som minder om et ord i koden, må du gerne antage det er en transkriberingsfejl"
		)
	if exercise_context:
		parts.append(
			"Opgavens mål (hvad programmet skal gøre):\n"
			f"{exercise_context}\n\n"
		)
	if verification_result is not None:
		status = (
			"Opgaven er verificeret som løst."
			if verification_result["solution_correct"]
			else "Opgaven er ikke verificeret som løst."
		)
		parts.append(
			"Resultat af den uafhængige kontrol af den aktuelle kode:\n"
			f"{status}\n"
			f"Faktisk output fra kørslen:\n{verification_result['output']}\n\n"
		)
	notes = format_teacher_notes(teacher_notes)
	if notes:
		parts.append(
			"Lærernoter (kun til dig, må aldrig citeres eller afsløres):\n"
			f"{notes}\n\n"
		)
	if student_analysis:
		parts.append(
			"Vejledende analyse af elevens seneste svar (brug vægtene og "
			"fortolkningsreglerne i systembeskeden):\n"
			f"{json.dumps(student_analysis, ensure_ascii=False)}\n\n"
		)
	if code is not None:
		parts.append(f"Aktuel kode i editoren (præcis tekst):\n```python\n{code}\n```\n\n")
		if previous_code is not None and previous_code != code:
			parts.append(
				"Tidligere kode i editoren (brug kun til at finde ændringer):\n"
				f"```python\n{previous_code}\n```\n\n"
			)

	if parts:
		current_message = "".join(parts) + f"Elevens seneste spørgsmål:\n{prompt}"
	else:
		current_message = prompt
	messages.append({"role": "user", "content": current_message})
	return messages


def _make_request(payload, stream=False):
	headers = {"Content-Type": "application/json"}
	if stream:
		headers["Accept"] = "text/event-stream"
	return Request(
		API_URL,
		data=json.dumps(payload).encode("utf-8"),
		headers=headers,
		method="POST",
	)


def _open(request):
	try:
		return urlopen(request)
	except HTTPError as error:
		details = error.read().decode("utf-8", errors="replace")
		raise RuntimeError(
			f"LLM server returned HTTP {error.code}: {details}"
		) from error
	except URLError as error:
		raise RuntimeError(
			"Could not reach the LLM server at localhost:8000. "
			"Start it with start_llm.py first."
		) from error
	except (HTTPException, OSError) as error:
		raise RuntimeError(f"LLM server connection failed: {error}") from error


def ask(
	prompt,
	code=None,
	history=None,
	exercise_context=None,
	previous_code=None,
	teacher_notes=None,
	student_analysis=None,
	input_source="typed",
	verification_result=None,
):
	request = _make_request(
		{
			"model": MODEL_NAME,
			"messages": build_messages(
				prompt,
				code,
				history,
				exercise_context,
				previous_code,
				teacher_notes,
				student_analysis=student_analysis,
				input_source=input_source,
				verification_result=verification_result,
			),
			"max_tokens": MAX_TOKENS,
			"temperature": 0.2,
			"top_p": 0.95,
		}
	)
	with _open(request) as response:
		result = json.load(response)
	return result["choices"][0]["message"]["content"]


def ask_stream(
	prompt,
	code=None,
	history=None,
	exercise_context=None,
	previous_code=None,
	teacher_notes=None,
	student_analysis=None,
	input_source="typed",
	verification_result=None,
):
	request = _make_request(
		{
			"model": MODEL_NAME,
			"messages": build_messages(
				prompt,
				code,
				history,
				exercise_context,
				previous_code,
				teacher_notes,
				student_analysis=student_analysis,
				input_source=input_source,
				verification_result=verification_result,
			),
			"stream": True,
			"max_tokens": MAX_TOKENS,
			"temperature": 0.2,
			"top_p": 0.95,
		},
		stream=True,
	)
	response = _open(request)

	def iter_tokens():
		try:
			complete = False
			for line in response:
				if not line.startswith(b"data:"):
					continue
				data = line[5:].strip()
				if data == b"[DONE]":
					complete = True
					break
				try:
					chunk = json.loads(data)
				except json.JSONDecodeError as error:
					raise RuntimeError(
						"LLM server returned an invalid streaming response."
					) from error
				if not isinstance(chunk, dict):
					raise RuntimeError(
						"LLM server returned an invalid streaming response."
					)
				if "error" in chunk:
					error = chunk["error"]
					message = error.get("message") if isinstance(error, dict) else None
					raise RuntimeError(message or "LLM generation failed.")
				try:
					delta = chunk["choices"][0]["delta"]
				except (KeyError, IndexError, TypeError) as error:
					raise RuntimeError(
						"LLM server returned an invalid streaming response."
					) from error
				content = delta.get("content") if isinstance(delta, dict) else None
				if content:
					yield content
			if not complete:
				raise RuntimeError(
					"LLM server ended the response before generation completed."
				)
		except (HTTPException, OSError) as error:
			raise RuntimeError(f"LLM server streaming connection failed: {error}") from error
		finally:
			response.close()

	return iter_tokens()

def verify_solution(
    exercise_prompt,
    verification_criteria,
    code,
    output,
    error=None,
    student_analysis=None,
):
    classification = None
    if student_analysis is not None:
        if not isinstance(student_analysis, dict):
            raise ValueError("Student analysis must be an object.")
        classification = student_analysis.get("classification")
        if (
            not isinstance(classification, str)
            or classification not in CONCEPTUAL_SUPPORT_BY_LABEL
        ):
            raise ValueError("Student analysis has an unknown classification.")

    messages = [
        {
            "role": "system",
            "content": VERIFICATION_PROMPT
        },
        {
            "role": "user",
            "content": (
                f"Assignment:\n{exercise_prompt}\n\n"
                f"Verification criteria:\n"
                f"{json.dumps(verification_criteria, ensure_ascii=False)}\n\n"
                f"Student code:\n{code}\n\n"
                f"Execution output:\n{output}\n\n"
                f"Execution error:\n{error or 'None'}"
            )
        }
    ]

    request = _make_request({
        "model": MODEL_NAME,
        "messages": messages,
        "max_tokens": 10,
        "temperature": 0
    })

    with _open(request) as response:
        result = json.load(response)

    answer = result["choices"][0]["message"]["content"].strip()
    solution_correct = answer.upper() == "TRUE"

    return {
        "solution_correct": solution_correct,
        "speak_praise": (
            solution_correct
            and classification in {"partial", "correct"}
        ),
    }
import { driver } from 'driver.js'
import 'driver.js/dist/driver.css'
import { useEffect, useRef, useState } from 'react'
import { Check, House, List, Mic, MicOff } from 'lucide-react'
import pearSprite from './assets/pearProgrammerSprite.png'
import pearExplainingSprite from './assets/pearProgrammerExplainingSprite.png'
import pearHappySprite from './assets/pearProgrammerHAPPYSprite.png'
import pearThinkingSprite from './assets/pearProgrammerThinkingSprite.png'
import pearKnowledgeIcon from './assets/PearKnowledgeIcon.png'
import { exercises, exercisesByCategory } from './exercises.js'
import cleanSpeechText from './speechText.js'
import './MainPage.css'
import './MainPage.compiler.css'
const MAX_HISTORY_MESSAGES = 12
const MAX_HISTORY_CHARACTERS = 8_000
const SPEAK_PRAISE_TEXT = 'Godt gået, din forklaring er korrekt.'
const CHAT_SAVE_WARNINGS = new Set([
  'The answer was generated but could not be saved.',
  'The answer was generated but the user was not found, so it was not saved.',
])
const RECORDING_SAMPLE_RATE = 16_000
const SPEECH_SILENCE_DURATION = 3_000
const SPEECH_VOLUME_THRESHOLD = 0.012
const MIN_LOCAL_SPEECH_BUFFERS = 3
function createWavBlob(chunks, sampleRate) {
  const sampleCount = chunks.reduce((total, chunk) => total + chunk.length, 0)
  const input = new Float32Array(sampleCount)
  let inputOffset = 0
  for (const chunk of chunks) {
    input.set(chunk, inputOffset)
    inputOffset += chunk.length
  }
  const outputSampleCount = Math.floor(
    (sampleCount * RECORDING_SAMPLE_RATE) / sampleRate,
  )
  if (outputSampleCount === 0) {
    return null
  }
  const buffer = new ArrayBuffer(44 + outputSampleCount * 2)
  const view = new DataView(buffer)
  const writeText = (offset, text) => {
    for (let index = 0; index < text.length; index += 1) {
      view.setUint8(offset + index, text.charCodeAt(index))
    }
  }
  writeText(0, 'RIFF')
  view.setUint32(4, 36 + outputSampleCount * 2, true)
  writeText(8, 'WAVE')
  writeText(12, 'fmt ')
  view.setUint32(16, 16, true)
  view.setUint16(20, 1, true)
  view.setUint16(22, 1, true)
  view.setUint32(24, RECORDING_SAMPLE_RATE, true)
  view.setUint32(28, RECORDING_SAMPLE_RATE * 2, true)
  view.setUint16(32, 2, true)
  view.setUint16(34, 16, true)
  writeText(36, 'data')
  view.setUint32(40, outputSampleCount * 2, true)
  for (let index = 0; index < outputSampleCount; index += 1) {
    const position = (index * sampleRate) / RECORDING_SAMPLE_RATE
    const lowerIndex = Math.floor(position)
    const upperIndex = Math.min(lowerIndex + 1, sampleCount - 1)
    const fraction = position - lowerIndex
    const sample =
      input[lowerIndex] + (input[upperIndex] - input[lowerIndex]) * fraction
    const pcmSample = Math.max(-1, Math.min(1, sample))
    view.setInt16(
      44 + index * 2,
      pcmSample < 0 ? pcmSample * 0x8000 : pcmSample * 0x7fff,
      true,
    )
  }
  return new Blob([buffer], { type: 'audio/wav' })
}
//Get the most recent messages from the chat history
function getRecentHistory(messages) {
  let startIndex = messages.length
  let characterCount = 0
  while (startIndex >= 2 && messages.length - startIndex < MAX_HISTORY_MESSAGES) {
    const userMessage = messages[startIndex - 2]
    const assistantMessage = messages[startIndex - 1]
    const pairLength = userMessage.content.length + assistantMessage.content.length
    if (characterCount + pairLength > MAX_HISTORY_CHARACTERS) {
      if (startIndex === messages.length) {
        const userContent = userMessage.content.slice(-MAX_HISTORY_CHARACTERS)
        const assistantContent = assistantMessage.content.slice(
          0,
          MAX_HISTORY_CHARACTERS - userContent.length,
        )
        return [
          { ...userMessage, content: userContent },
          { ...assistantMessage, content: assistantContent },
        ]
      }
      break
    }
    characterCount += pairLength
    startIndex -= 2
  }
  return messages.slice(startIndex)
}
function findPythonCommentStart(line, multilineString) {
  let quote = multilineString.quote
  let isTripleQuoted = multilineString.isTripleQuoted
  for (let index = 0; index < line.length; index += 1) {
    const character = line[index]
    if (quote) {
      if (character === '\\') {
        index += 1
      } else if (
        isTripleQuoted &&
        line.startsWith(quote.repeat(3), index)
      ) {
        quote = null
        isTripleQuoted = false
        index += 2
      } else if (!isTripleQuoted && character === quote) {
        quote = null
      }
      continue
    }
    if (character === '#') {
      return index
    }
    if (character === "'" || character === '"') {
      quote = character
      isTripleQuoted = line.startsWith(character.repeat(3), index)
      if (isTripleQuoted) {
        index += 2
      }
    }
  }
  multilineString.quote = isTripleQuoted ? quote : null
  multilineString.isTripleQuoted = isTripleQuoted
  return -1
}
function renderHighlightedPython(code) {
  const multilineString = { quote: null, isTripleQuoted: false }
  const lines = code.split('\n')
  return lines.map((line, index) => {
    const commentStart = findPythonCommentStart(line, multilineString)
    return (
      <span key={index}>
        {commentStart < 0 ? (
          line
        ) : (
          <>
            {line.slice(0, commentStart)}
            <span className="editor-comment">{line.slice(commentStart)}</span>
          </>
        )}
        {index < lines.length - 1 ? '\n' : ''}
      </span>
    )
  })
}
async function* readServerEvents(response) {
  const reader = response.body?.getReader()
  if (!reader) {
    throw new Error('The server did not start a streaming response.')
  }
  const decoder = new TextDecoder()
  let buffer = ''
  try {
    while (true) {
      const { done, value } = await reader.read()
      buffer += decoder.decode(value, { stream: !done })
      const events = buffer.split(/\r?\n\r?\n/)
      buffer = events.pop() ?? ''
      for (const event of events) {
        const data = event
          .split(/\r?\n/)
          .find((line) => line.startsWith('data:'))
          ?.slice(5)
          .trim()
        if (data) {
          yield JSON.parse(data)
        }
      }
      if (done) {
        break
      }
    }
    if (buffer.trim()) {
      const data = buffer
        .split(/\r?\n/)
        .find((line) => line.startsWith('data:'))
        ?.slice(5)
        .trim()
      if (data) {
        yield JSON.parse(data)
      }
    }
  } finally {
    reader.releaseLock()
  }
}
async function readJsonResponse(response, service) {
  if (!response.headers.get('content-type')?.includes('application/json')) {
    throw new Error(`${service} returned a non-JSON response (${response.status}).`)
  }
  const body = await response.text()
  if (!body.trim()) {
    throw new Error(`${service} returned an empty response (${response.status}).`)
  }
  try {
    return JSON.parse(body)
  } catch (error) {
    if (error instanceof SyntaxError) {
      throw new Error(`${service} returned invalid JSON (${response.status}).`)
    }
    throw error
  }
}
async function getResponseError(response, service) {
  if (response.headers.get('content-type')?.includes('application/json')) {
    const body = await response.text()
    if (body.trim()) {
      try {
        const result = JSON.parse(body)
        if (typeof result?.error === 'string') {
          return result.error
        }
      } catch (error) {
        if (!(error instanceof SyntaxError)) {
          throw error
        }
      }
    }
  }
  return `${service} request failed (${response.status}).`
}
function MainPage({ condition = 'A' }) {
  const isTextOnly = condition === 'B'
  const isNoAssistance = condition === 'C'
  const userId = sessionStorage.getItem('pear-user-id')
  const tutorialKey = `pear-tutorial-seen:${userId}`
  const [showTutorial, setShowTutorial] = useState(
    () => Boolean(userId) && sessionStorage.getItem(tutorialKey) !== 'true',
  )
  const [isCategoryDialogOpen, setIsCategoryDialogOpen] = useState(!showTutorial)
  //vi bruger id nu tjekker om det førster login så viser den tut
  const [tutorialStep, setTutorialStep] = useState(null)
const tutorialSprites = {
  2: pearExplainingSprite,
  3: pearHappySprite,
  4: pearExplainingSprite,
  5: pearThinkingSprite,
  6: pearExplainingSprite,
}
  const [isChatLogOpen, setIsChatLogOpen] = useState(false)
  const categoryDialogRef = useRef(null)
  const [selectedCategory, setSelectedCategory] = useState(
    () => new URLSearchParams(window.location.search).get('category') ?? '',
  )
  const [exerciseIndex, setExerciseIndex] = useState(0)
    const progressKey = `pear-solved-exercises:${userId}:${condition}`
  const [solvedExerciseIds, setSolvedExerciseIds] = useState(() => {
    if (!userId) return []

    try {
      const saved = JSON.parse(sessionStorage.getItem(progressKey) ?? '[]')
      return Array.isArray(saved) ? saved : []
    } catch {
      return []
    }
  })

  useEffect(() => {
    if (userId) {
      sessionStorage.setItem(progressKey, JSON.stringify(solvedExerciseIds))
    }
  }, [userId, progressKey, solvedExerciseIds])
  const [questionDraft, setQuestionDraft] = useState('')
  const exerciseDraftsRef = useRef(new Map())
  const categoryExercises = exercisesByCategory[selectedCategory] ?? []
    const solvedCount = categoryExercises.filter((_, index) =>
    solvedExerciseIds.includes(`${selectedCategory}-${index + 1}`),
  ).length
  const selectedExercise = categoryExercises[exerciseIndex]
  const selectedExerciseId =
    selectedCategory && selectedExercise
      ? `${selectedCategory}-${exerciseIndex + 1}`
      : null
  //States of initial code, scroll position of the editor, and line count for line numbers
  const [code, setCode] = useState(
    selectedExercise?.starterCode ?? '# Vælg en kategori for at indlæse dens opgave.\n',
  )
  const lineCount = code.split('\n').length
  const previousSubmittedCodeRef = useRef(
    selectedExercise?.starterCode ?? '# Vælg en kategori for at indlæse dens opgave.\n',
  )
  const [editorScrollTop, setEditorScrollTop] = useState(0)
  const [editorScrollLeft, setEditorScrollLeft] = useState(0)
  const [pendingQuestion, setPendingQuestion] = useState('')
  const [isSending, setIsSending] = useState(false)
  const [streamingAnswer, setStreamingAnswer] = useState('')
  const [speechAudioUrl, setSpeechAudioUrl] = useState('')
  const [playingSpeechUrl, setPlayingSpeechUrl] = useState('')
  const llmFinishedAtRef = useRef(null);
  const [isConfidenceDialogOpen, setIsConfidenceDialogOpen] = useState(false)
  const [confidence, setConfidence] = useState(50)
  const [beliefText, setBeliefText] = useState('')
  const [showHappySprite, setShowHappySprite] = useState(false)
  const speechAudioRef = useRef(null)
  const [isMicrophoneMuted, setIsMicrophoneMuted] = useState(true)
    const [micLevels, setMicLevels] = useState(() => Array(7).fill(0))
  const [isMicrophoneStarting, setIsMicrophoneStarting] = useState(false)
  const [isSavingRecording, setIsSavingRecording] = useState(false)
  const microphoneCaptureRef = useRef(null)
  const assistantBusyRef = useRef(false)
  const pendingRecordingSavesRef = useRef(0)
  const recordingSaveQueueRef = useRef(Promise.resolve())
  const sendQuestionRef = useRef(null)
  const [sentCodeCharacters, setSentCodeCharacters] = useState(null)
  const [history, setHistory] = useState([])
  const studentAnalysisRef = useRef(null)
    useEffect(() => {
    const audio = speechAudioRef.current
    if (!speechAudioUrl || !audio) return
    let active = true
    function handlePlaying() {
    setPlayingSpeechUrl(speechAudioUrl);

    if (llmFinishedAtRef.current !== null) {
        const latency = performance.now() - llmFinishedAtRef.current;

        console.log(
            `LLM → TTS latency: ${latency.toFixed(2)} ms`
        );

        llmFinishedAtRef.current = null;
    }
  }
    function handleWaiting() {
      setPlayingSpeechUrl('')
    }
    function finishPlayback() {
      if (!active) return
      active = false
      assistantBusyRef.current = false
      setPlayingSpeechUrl('')
      setSpeechAudioUrl((currentUrl) =>
        currentUrl === speechAudioUrl ? '' : currentUrl,
      )
    }
    function handleAudioError() {
      if (!active) return
      console.warn('Audio playback failed.')
      finishPlayback()
    }
    audio.addEventListener('playing', handlePlaying)
    audio.addEventListener('waiting', handleWaiting)
    audio.addEventListener('pause', finishPlayback)
    audio.addEventListener('ended', finishPlayback)
    audio.addEventListener('error', handleAudioError)
    audio.load()
    audio.play().catch((error) => {
      if (!active) return
      console.warn('Audio playback failed.', error)
      finishPlayback()
    })
    return () => {
      active = false
      audio.removeEventListener('playing', handlePlaying)
      audio.removeEventListener('waiting', handleWaiting)
      audio.removeEventListener('pause', finishPlayback)
      audio.removeEventListener('ended', finishPlayback)
      audio.removeEventListener('error', handleAudioError)
      audio.pause()
    }
  }, [speechAudioUrl])
// Python code editor state
const [consoleOutput, setConsoleOutput] = useState('Tryk på kør kode for at se output her.')
const [solutionCorrect, setSolutionCorrect] = useState(null)
const [isVerifying, setIsVerifying] = useState(false)
const verificationRunsRef = useRef(new Map())
const latestSuccessfulRunRef = useRef(null)
const [completionPraiseShown, setCompletionPraiseShown] = useState(false)
const [codeWorks, setCodeWorks] = useState(false)
const [hasRunCode, setHasRunCode] = useState(false)
const [isRunningCode, setIsRunningCode] = useState(false)
const [runCount, setRunCount] = useState(null)
const pythonWorkerRef = useRef(null)
const runIdRef = useRef(0)
const runStartsRef = useRef(new Map())
  function flushRecording(capture) {
    if (!capture.hasSpeech) {
      return
    }
    const chunks = capture.chunks
    capture.chunks = []
    capture.speechStartChunks = []
    capture.hasSpeech = false
    capture.consecutiveSpeechBuffers = 0
    capture.lastSpeechAt = 0
    void saveRecording(chunks, capture.sampleRate)
  }
  async function saveRecording(chunks, sampleRate) {
    const recording = createWavBlob(chunks, sampleRate)
    if (!recording) {
      return
    }
    pendingRecordingSavesRef.current += 1
    setIsSavingRecording(true)
    try {
      const saveRequest = recordingSaveQueueRef.current.then(async () => {
        const response = await fetch('/api/audio-recording', {
          method: 'POST',
          headers: { 'Content-Type': 'audio/wav' },
          body: recording,
        })
        if (!response.ok) {
          if (response.status === 422) {
            return
          }
          throw new Error(await getResponseError(response, 'Audio recording API'))
        }
        const result = await readJsonResponse(response, 'Audio recording API')
        if (result.fileName !== 'recording.wav') {
          throw new Error('The server did not confirm the generated audio file.')
        }
        if (typeof result.transcription !== 'string') {
          throw new Error('The server returned an invalid transcription.')
        }
        if (
          !result.sileroVad ||
          !Array.isArray(result.sileroVad.pauses_durations)
        ) {
          throw new Error('The server returned invalid Silero VAD results.')
        }
        const transcript = result.transcription.trim()
        if (transcript) {
          if (!sendQuestionRef.current) {
            throw new Error('The transcribed speech could not be sent.')
          }
          await sendQuestionRef.current(transcript, {
            inputSource: 'hviske_transcription',
            sileroVad: result.sileroVad,
          })
        }
      })
      recordingSaveQueueRef.current = saveRequest.catch(() => {})
      await saveRequest
    } catch (error) {
      console.error('Could not save the recording.', error)
    } finally {
      pendingRecordingSavesRef.current -= 1
      setIsSavingRecording(pendingRecordingSavesRef.current > 0)
    }
  }
  async function stopMicrophoneCapture(saveSpeech = true) {
    const capture = microphoneCaptureRef.current
    microphoneCaptureRef.current = null
    if (!capture) {
      return
    }
    capture.processor.onaudioprocess = null
    capture.stream.getTracks().forEach((track) => track.stop())
    capture.source.disconnect()
    capture.processor.disconnect()
    capture.silentGain.disconnect()
    if (capture.context.state !== 'closed') {
      void capture.context.close().catch((error) => {
        if (saveSpeech) {
          console.error('Could not close the microphone audio context.', error)
        }
      })
    }
    if (saveSpeech) {
      flushRecording(capture)
    }
  }
  async function startMicrophoneCapture() {
    let stream
    let context
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      })
      context = new window.AudioContext()
      await context.resume()
      const source = context.createMediaStreamSource(stream)
      const processor = context.createScriptProcessor(4096, 1, 1)
      const silentGain = context.createGain()
      silentGain.gain.value = 0
      const capture = {
        stream,
        context,
        source,
        processor,
        silentGain,
        sampleRate: context.sampleRate,
        chunks: [],
        speechStartChunks: [],
        hasSpeech: false,
        consecutiveSpeechBuffers: 0,
        lastSpeechAt: 0,
      }
      processor.onaudioprocess = (event) => {
        if (microphoneCaptureRef.current !== capture) {
          return
        }
        const samples = new Float32Array(event.inputBuffer.getChannelData(0))
        let sumSquares = 0
        for (const sample of samples) {
          sumSquares += sample * sample
        }
        const volume = Math.sqrt(sumSquares / samples.length)
        const displayLevel = Math.min(volume / (SPEECH_VOLUME_THRESHOLD * 4), 1)
        setMicLevels((previous) => [...previous.slice(1), displayLevel])
        const now = event.timeStamp
        if (assistantBusyRef.current || pendingRecordingSavesRef.current > 0) {
          capture.chunks = []
          capture.speechStartChunks = []
          capture.hasSpeech = false
          capture.consecutiveSpeechBuffers = 0
          capture.lastSpeechAt = 0
          return
        }

        if (!capture.hasSpeech) {
          if (volume >= SPEECH_VOLUME_THRESHOLD) {
            capture.speechStartChunks.push(samples)
            capture.consecutiveSpeechBuffers += 1
            if (capture.consecutiveSpeechBuffers >= MIN_LOCAL_SPEECH_BUFFERS) {
              capture.chunks.push(...capture.speechStartChunks)
              capture.speechStartChunks = []
              capture.hasSpeech = true
              capture.lastSpeechAt = now
            }
          } else {
            capture.speechStartChunks = []
            capture.consecutiveSpeechBuffers = 0
          }
        } else {
          capture.chunks.push(samples)
          if (volume >= SPEECH_VOLUME_THRESHOLD) {
            capture.lastSpeechAt = now
          }
          if (now - capture.lastSpeechAt >= SPEECH_SILENCE_DURATION) {
            flushRecording(capture)
          }
        }
      }
      microphoneCaptureRef.current = capture
      source.connect(processor)
      processor.connect(silentGain)
      silentGain.connect(context.destination)
      setMicLevels(Array(7).fill(0))
      setIsMicrophoneMuted(false)
      setIsMicrophoneMuted(false)
    } catch (error) {
      stream?.getTracks().forEach((track) => track.stop())
      if (context && context.state !== 'closed') {
        await context.close()
      }
      throw error
    }
  }
  async function handleMicrophoneToggle() {
    if (isMicrophoneMuted) {
      setIsMicrophoneStarting(true)
      try {
        await startMicrophoneCapture()
      } catch (error) {
        console.error('Could not access the microphone.', error)
      } finally {
        setIsMicrophoneStarting(false)
      }
      return
    }
    await stopMicrophoneCapture()
    setIsMicrophoneMuted(true)
  }
  useEffect(() => () => {
    void stopMicrophoneCapture(false)
  }, [])
useEffect(() => {
  if (!userId) return
  let cancelled = false
  async function loadRunCount() {
    try {
      const response = await fetch(
        `/api/run-count?userId=${encodeURIComponent(userId)}`,
      )
      if (!response.ok) {
        throw new Error(await getResponseError(response, 'Run count API'))
      }
      const result = await readJsonResponse(response, 'Run count API')
      if (!Number.isInteger(result.runCount) || result.runCount < 0) {
        throw new Error('The server returned an invalid run count.')
      }
      if (!cancelled) {
        setRunCount((current) =>
          current === null ? result.runCount : Math.max(current, result.runCount),
        )
      }
    } catch (error) {
      if (!cancelled) {
        console.error('Could not load run count.', error)
      }
    }
  }
  loadRunCount()
  return () => {
    cancelled = true
  }
}, [userId])
useEffect(() => {
  try {
    const historyStorageKey = 'pear-programmer-chat-history-v4'
    window.localStorage.removeItem(historyStorageKey)
    Object.keys(exercises).forEach((category) => {
      window.localStorage.removeItem(`${historyStorageKey}:${category}`)
    })
  } catch (error) {
    console.error('Could not remove previously saved chat history.', error)
  }
}, [])
 useEffect(() => {
    if (!showTutorial) return
    let disposed = false
    const tour = driver({
      showProgress: true,
      overlayOpacity: 0.4,
onHighlightStarted: (_element, _step, { state }) => {
  setTutorialStep((state.activeIndex ?? 0) + 1)
},
      disableActiveInteraction: true,
      nextBtnText: 'Næste',
      prevBtnText: 'Tilbage',
      doneBtnText: 'Vælg kategori',
      closeBtnLabel: 'Spring tutorialen over',
      steps: [
        ...(!isNoAssistance
          ? [
              {
                element: '.pear-preview',
                popover: {
                  title: 'Hej, jeg er Per!',
                  description:
                    'Vi finder fejl i små Python-programmer sammen. Jeg stiller spørgsmål og diskuterer med dig, så du selv kan finde frem til en rettelse.',
                },
              },
            ]
          : []),
        {
          element: '.code-editor',
          popover: {
            title: 'Ret koden her',
            description:
              'Hver opgave starter med et lille stykke kode. Her kan du slette eller tilføje kode linjer.',
          },
        },
        {
          element: '.python-console',
          popover: {
            title: 'Kør koden og se resultatet',
            description:
              'Brug "Kør kode" knappen for at se, hvad programmet udskriver, eller hvilken fejl der eventuelt opstår.',
          },
        },
        ...(!isTextOnly && !isNoAssistance
          ? [
              {
                element: '.microphone-toggle',
                popover: {
                  title: 'Mute/Unmute Knap',
                  description:
                    'Slå mikrofonen til, når du vil stille mig et spørgsmål eller svare på et af mine. Slå den fra igen, når du ikke taler, så jeg ikke opfanger støj og afbryder dig!',
                },
              },
            ]
          : []),
        ...(!isNoAssistance
          ? [
              {
                element: '.chat-log-toggle',
                popover: {
                  title: 'Se samtalen igen',
                  description: isTextOnly
                    ? 'Her kan du genlæse vores samtale.'
                    : 'Her kan du genlæse vores samtale, f.eks. hvis du bliver i tvivl om jeg måske hørte forkert.',
                },
              },
            ]
          : []),
        {
          element: '.category-toggle',
          popover: {
            title: 'Vælg lærings-kategori',
            description: 'Her kan du ændre kategori hvis du fortryder eller vil have en pause fra den nuværende opgave.',
          },
        },
      ],
      onDestroyed: () => {
        if (disposed) return 
        
        setTutorialStep(null)
        sessionStorage.setItem(tutorialKey, 'true')
        setShowTutorial(false)
        setIsCategoryDialogOpen(true)
      },
    })
    const frame = requestAnimationFrame(() => tour.drive())
    return () => {
      disposed = true
      cancelAnimationFrame(frame)
      if (tour.isActive()) tour.destroy()
    }
  }, [showTutorial, tutorialKey, isTextOnly, isNoAssistance])
  useEffect(() => {
    if (isCategoryDialogOpen && categoryDialogRef.current && !categoryDialogRef.current.open) {
      categoryDialogRef.current.showModal()
    }
  }, [isCategoryDialogOpen])
  // Start the Python worker once. Python runs away from the React UI thread.
  useEffect(() => {
    function recordCodeRunCompletion(runId, compiledCode, codeWorks) {
      const run = runStartsRef.current.get(runId)
      if (!userId || !run) return
      runStartsRef.current.delete(runId)
      fetch('/api/run-code', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          userId,
          submittedCode: run.submittedCode,
          exerciseId: run.exerciseId,
          conditionId: condition,
          confidence: run.confidence,
          beliefText: run.beliefText,
          compiledCode,
          codeWorks,
        }),
      })
        .then(async (response) => {
          if (!response.ok) {
            throw new Error(await getResponseError(response, 'Run tracking API'))
          }
          const result = await readJsonResponse(response, 'Run tracking API')
          if (!Number.isInteger(result.runNumber) || result.runNumber < 1) {
            throw new Error('The server returned an invalid run number.')
          }
          setRunCount((current) =>
            current === null ? result.runNumber : Math.max(current, result.runNumber),
          )
        })
        .catch((error) => {
          console.error('Could not save code run.', error)
        })
    }
    const worker = new Worker(`${import.meta.env.BASE_URL}python.worker.js`, {
      type: 'module',
    })
    pythonWorkerRef.current = worker
    worker.onmessage = (event) => {
  const result = event.data
  const verificationRun = verificationRunsRef.current.get(result.id)
  verificationRunsRef.current.delete(result.id)
  recordCodeRunCompletion(result.id, result.output, result.codeWorks)
  // Ignore older code runs
  if (result.id !== runIdRef.current) {
    return
  }
  setConsoleOutput(result.output)
  setCodeWorks(result.codeWorks)
  setHasRunCode(true)
  setIsRunningCode(false)
  latestSuccessfulRunRef.current = null
  // Only verify code that executed successfully
  if (
    result.codeWorks &&
    verificationRun?.exercisePrompt &&
    verificationRun.verificationCriteria.length > 0
  ) {
    latestSuccessfulRunRef.current = {
      ...verificationRun,
      output: result.output,
      runId: result.id,
    }
    verifySolution(
      verificationRun,
      verificationRun.code,
      result.output,
      result.id,
      true,
    )
  } else {
    setSolutionCorrect(false)
    if (!result.codeWorks) {
      incorrectCodeFeedback()
    }
  }
}
    worker.onerror = (event) => {
      const output = `Error in Python worker: ${event.message}`
      recordCodeRunCompletion(runIdRef.current, output, false)
      setConsoleOutput(output)
      setCodeWorks(false)
      setHasRunCode(true)
      setIsRunningCode(false)
    }
    return () => {
      worker.terminate()
      pythonWorkerRef.current = null
    }
  }, [condition, userId])
  //Handle button click for category selection
   function loadExercise(category, index) {
    const exercise = exercisesByCategory[category]?.[index]
    setSolutionCorrect(null)
    if (!exercise || isSending) return
    if (selectedExercise) {
      exerciseDraftsRef.current.set(selectedExercise, code)
    }
    setSelectedCategory(category)
    setExerciseIndex(index)
    setCode(exerciseDraftsRef.current.get(exercise) ?? exercise.starterCode)
    previousSubmittedCodeRef.current = exercise.starterCode
    setEditorScrollTop(0)
    setHistory([])
    studentAnalysisRef.current = null
    latestSuccessfulRunRef.current = null
    setCompletionPraiseShown(false)
    setSpeechAudioUrl('')
    setStreamingAnswer('')
    setSentCodeCharacters(null)
    runIdRef.current += 1
    setConsoleOutput('Tryk på kør kode for at se output her.')
    setCodeWorks(false)
    setHasRunCode(false)
    setIsRunningCode(false)
  }
  function handleCategorySelect(event) {
    const { value: category } = event.currentTarget
    if (!exercisesByCategory[category] || isSending) return
    if (category !== selectedCategory) {
      loadExercise(category, 0)
      window.history.replaceState(
        null,
        '',
        `${window.location.pathname}?category=${category}`,
      )
    }
    categoryDialogRef.current?.close()
  }
  function saveHistory(messages) {
    setHistory(messages)
  }
  async function speakFeedback(text) {
    if (isTextOnly || isNoAssistance) return

    assistantBusyRef.current = true
    try {
      const response = await fetch('/tts', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text }),
      })
      if (!response.ok) {
        throw new Error(await getResponseError(response, 'TTS server'))
      }
      const result = await readJsonResponse(response, 'TTS server')
      if (typeof result.audioUrl !== 'string') {
        throw new Error('The TTS server returned an invalid audio response.')
      }
      setSpeechAudioUrl(`${result.audioUrl}?v=${Date.now()}`)
    } catch (error) {
      assistantBusyRef.current = false
      console.warn('Speech could not be generated.', error)
    }
  }
  function incorrectCodeFeedback() {
    void speakFeedback('Hvorfor tror du den fejlede?')
  }
  function correctCodeFeedback() {
    void speakFeedback('Hvad tror du, der sker, når koden kører?')
  }
  async function sendQuestion(
    prompt,
    {
      exercise = selectedExercise,
      codeToSend = code,
      conversation = history,
      inputSource = 'typed',
      sileroVad = null,
    } = {},
  ) {
    const trimmedQuestion = prompt.trim()
    if (!trimmedQuestion) {
      return
    }
    assistantBusyRef.current = true
    let awaitingAudioPlayback = false
    const exerciseContext = exercise?.exercisePrompt ?? ''
    const previousCode = previousSubmittedCodeRef.current
    const completedRun = latestSuccessfulRunRef.current
    const verificationResult =
      completedRun &&
      completedRun.exerciseId === selectedExerciseId &&
      completedRun.code === codeToSend &&
      typeof completedRun.solutionCorrect === 'boolean'
        ? {
            solution_correct: completedRun.solutionCorrect,
            output: completedRun.output,
            verification_criteria: completedRun.verificationCriteria,
          }
        : null
    //Send a question to the backend API and handle the response
    setPendingQuestion(trimmedQuestion)
    setIsSending(true)
    setSpeechAudioUrl('')
    setStreamingAnswer('')
    setSentCodeCharacters(null)
    studentAnalysisRef.current = null
    try {
      const response = await fetch('/api/ask/stream', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          userId: window.sessionStorage.getItem('pear-user-id'),
          conditionId: condition,
          exerciseId: selectedExerciseId,
          question: trimmedQuestion,
          inputSource,
          sileroVad,
          code: codeToSend,
          previousCode,
          history: getRecentHistory(conversation),
          exerciseContext,
          verificationResult,
        }),
      })
      if (!response.ok) {
        throw new Error(await getResponseError(response, 'Prompt API'))
      }
      if (response.headers.get('content-type')?.includes('text/event-stream') !== true) {
        throw new Error('The server returned an invalid streaming response.')
      }
      const codeCharacters = Number(response.headers.get('x-code-characters'))
      if (codeCharacters !== codeToSend.length) {
        throw new Error(
          'The prompt API did not confirm the editor code. Restart prompt_server.py and try again.',
        )
      }
      const praiseVerifiedSolution = verificationResult?.solution_correct === true
      let answer = praiseVerifiedSolution ? SPEAK_PRAISE_TEXT : ''
      let responseComplete = false
      let speakPraiseReceived = praiseVerifiedSolution
      if (praiseVerifiedSolution) {
        setStreamingAnswer(answer)
        setCompletionPraiseShown(true)
      }
      for await (const event of readServerEvents(response)) {
        if (event.speakPraise === true) {
          if (typeof event.answer !== 'string') {
            throw new Error('The server returned an invalid praise response.')
          }
          speakPraiseReceived = true
          answer = praiseVerifiedSolution ? SPEAK_PRAISE_TEXT : event.answer
          setStreamingAnswer(answer)
          setCompletionPraiseShown(true)
        } else if (typeof event.token === 'string' && !speakPraiseReceived) {
          answer += event.token
          setStreamingAnswer(answer)
        } else if (typeof event.warning === 'string') {
          if (isTextOnly && CHAT_SAVE_WARNINGS.has(event.warning)) {
            console.warn('Prompt API reported a chat-save warning.', event.warning)
          } else {
            console.warn('Prompt API reported a warning.', event.warning)
          }
        } else if (
          event.studentAnalysis &&
          typeof event.studentAnalysis === 'object'
        ) {
          studentAnalysisRef.current = event.studentAnalysis
          if (
            verificationResult?.solution_correct &&
            ['correct', 'partial'].includes(event.studentAnalysis.classification)
          ) {
            setCompletionPraiseShown(true)
          }
        } else if (typeof event.error === 'string') {
          throw new Error(event.error)
        } else if (event.done === true) {
          if (!isTextOnly && !speakPraiseReceived) {
            llmFinishedAtRef.current = performance.now()
          }
          responseComplete = true
        }
      }
      if (!responseComplete) {
        throw new Error('The server ended the response before generation completed.')
      }
      saveHistory([
        ...conversation,
        { role: 'user', content: trimmedQuestion },
        { role: 'assistant', content: answer },
      ])
      if (isTextOnly) {
        setQuestionDraft('')
      }
      setPendingQuestion('')
      setStreamingAnswer('')
      previousSubmittedCodeRef.current = codeToSend
      setSentCodeCharacters(codeCharacters)
      if (!isTextOnly) {
        try {
          const speechResponse = await fetch('/tts', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ text: cleanSpeechText(answer) }),
          })
          if (!speechResponse.ok) {
            throw new Error(await getResponseError(speechResponse, 'TTS server'))
          }
          const result = await readJsonResponse(speechResponse, 'TTS server')
          if (typeof result.audioUrl !== 'string') {
            throw new Error('The TTS server returned an invalid audio response.')
          }
          setSpeechAudioUrl(`${result.audioUrl}?v=${Date.now()}`)
          awaitingAudioPlayback = true
        } catch (error) {
          console.warn('Speech could not be generated.', error)
        }
      }
    } catch (error) {
      console.error('Could not send the question.', error)
    } finally {
      setPendingQuestion('')
      setIsSending(false)
      if (!awaitingAudioPlayback) {
        assistantBusyRef.current = false
      }
    }
  }
  useEffect(() => {
    sendQuestionRef.current = sendQuestion
  })
  function handleQuestionSubmit(event) {
    event.preventDefault()
    const question = questionDraft.trim()
    if (!question || isSending) return
    void sendQuestion(question)
  }
  function handleQuestionKeyDown(event) {
    if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing) {
      return
    }

    event.preventDefault()
    event.currentTarget.form?.requestSubmit()
  }
  async function verifySolution(
    exercise,
    code,
    output,
    runId,
    speakExecutionFeedback = false,
  ) {
  setIsVerifying(true)
  setSolutionCorrect(null)
  try {
    const response = await fetch('/api/verify-solution', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        exercisePrompt: exercise.exercisePrompt,
        verificationCriteria: exercise.verificationCriteria,
        code,
        output,
        error: null,
        studentAnalysis: studentAnalysisRef.current,
        userId,
        conditionId: condition,
        exerciseId: exercise.exerciseId,
      }),
    })
    if (!response.ok) {
      throw new Error(
        await getResponseError(response, 'Solution verification API')
      )
    }
    const result = await readJsonResponse(
      response,
      'Solution verification API'
    )
    if (
      typeof result.solutionCorrect !== 'boolean' ||
      typeof result.speakPraise !== 'boolean'
    ) {
      throw new Error('The verification API returned an invalid result.')
    }
    if (runId === runIdRef.current) {
    setSolutionCorrect(result.solutionCorrect)
    if (latestSuccessfulRunRef.current?.runId === runId) {
      latestSuccessfulRunRef.current.solutionCorrect = result.solutionCorrect
    }
    setShowHappySprite(result.solutionCorrect)
    if (result.speakPraise) {
      setCompletionPraiseShown(true)
    }
        if (result.solutionCorrect) {
      const solvedId = exercise.exerciseId

      if (solvedId) {
        setSolvedExerciseIds((previous) =>
          previous.includes(solvedId) ? previous : [...previous, solvedId],
        )
      }

      if (speakExecutionFeedback) {
        correctCodeFeedback()
      }
    } else if (speakExecutionFeedback) {
      incorrectCodeFeedback()
    }
}
  } catch (error) {
  if (runId === runIdRef.current) {
      console.error('Could not verify the solution.', error)
  }
} finally {
  if (runId === runIdRef.current) {
    setIsVerifying(false)
  }
}
}
  //Clear the chat history
  function handleClearHistory() {
    saveHistory([])
    setStreamingAnswer('')
  }
  //Handle the tab key in the code editor to insert spaces instead of browser default behavior
  function handleEditorKeyDown(event) {
    if (event.key !== 'Tab') {
      return
    }
    event.preventDefault()
    const editor = event.currentTarget
    editor.setRangeText('  ', editor.selectionStart, editor.selectionEnd, 'end')
    setCode(editor.value)
    setCodeWorks(false)
    setHasRunCode(false)
  }
  
  function handleCodeChange(event) {
    setCode(event.target.value)
    setCodeWorks(false)
    setHasRunCode(false)
    setSolutionCorrect(null)
    setCompletionPraiseShown(false)
    latestSuccessfulRunRef.current = null
  }
  function executeCode(confidenceRating, studentbelief) {
    if (!code.trim()) {
      setConsoleOutput('Du har ikke skrevet nogen kode. Skriv noget kode og prøv igen.')
      setCodeWorks(false)
      setHasRunCode(true)
      return
    }

    
    if (!pythonWorkerRef.current) {
      setConsoleOutput('Python kan ikke compile koden. Prøv at genindlæse siden')
      setCodeWorks(false)
      setHasRunCode(true)
      return
    }
    const runId = runIdRef.current + 1
    runIdRef.current = runId
    setIsRunningCode(true)
    setSolutionCorrect(null)
    setCompletionPraiseShown(false)
    latestSuccessfulRunRef.current = null
    studentAnalysisRef.current = null
    verificationRunsRef.current.set(runId, {
      exercisePrompt: selectedExercise?.exercisePrompt ?? '',
      verificationCriteria: selectedExercise?.verificationCriteria ?? [],
      code,
      exerciseId: selectedExerciseId,
    })
    setConsoleOutput('Kører kode...')
    setCodeWorks(false)
    setHasRunCode(false)
    if (userId) {
      runStartsRef.current.set(runId, {
        submittedCode: code,
        exerciseId: selectedExerciseId,
        confidence: confidenceRating,
        beliefText: studentbelief,
      })
    }
    // Send Python code to the worker
    pythonWorkerRef.current.postMessage({
      id: runId,
      code,
    })
  }
function handleRunCode() {
  if (isRunningCode) return

  setConfidence(50)
  setBeliefText('')
  setIsConfidenceDialogOpen(true)
}

function confirmConfidenceAndRun() {
  setIsConfidenceDialogOpen(false)
  executeCode(confidence, beliefText)
}


  const isPerSpeaking =
    !isTextOnly &&
    !isNoAssistance &&
    Boolean(speechAudioUrl) &&
    playingSpeechUrl === speechAudioUrl
  const isPerBusy =
    isSending || (!isTextOnly && !isNoAssistance && Boolean(speechAudioUrl))
  const isPerHappy = solutionCorrect === true && showHappySprite
  useEffect(() => {
    if (!isPerHappy || isPerBusy || showTutorial) return
    const timeout = window.setTimeout(() => setShowHappySprite(false), 1800)
    return () => window.clearTimeout(timeout)
  }, [isPerHappy, isPerBusy, showTutorial])
  let currentPearSprite = pearSprite
  if (showTutorial) {
    currentPearSprite = tutorialSprites[tutorialStep] ?? pearSprite
    } else if (isPerSpeaking || (isTextOnly && isSending && streamingAnswer.trim())) {
    currentPearSprite = pearExplainingSprite
  } else if (isPerBusy) {
    currentPearSprite = pearThinkingSprite
  } else if (isPerHappy) {
    currentPearSprite = pearHappySprite
  }
  const chatLogPanel = (isChatLogOpen || isTextOnly) && (
    <section
      className={`chat-log-panel${isTextOnly ? ' text-chat-log-panel' : ''}`}
      id="chat-log-panel"
      aria-label="Chat log"
    >
      {!isTextOnly && !isNoAssistance && (
        <header className="prompt-history-header">
          <span>Historik</span>
          <button
            className="prompt-clear-history"
            type="button"
            onClick={handleClearHistory}
            disabled={isSending}
          >
            Ryd historik
          </button>
        </header>
      )}
      {history.map((message, index) => (
        <article
          className={`prompt-message prompt-message-${message.role}`}
          key={`${index}-${message.role}`}
        >
          <strong>{message.role === 'user' ? 'Dig' : 'Per'}</strong>
          <p>{message.content}</p>
        </article>
      ))}
      {pendingQuestion && (
        <article className="prompt-message prompt-message-user">
          <strong>Dig</strong>
          <p>{pendingQuestion}</p>
        </article>
      )}
      {streamingAnswer && (
        <article className="prompt-message prompt-message-assistant">
          <strong>Per</strong>
          <p>{streamingAnswer}</p>
        </article>
      )}
      {!history.length && !streamingAnswer && (
        <p className="chat-log-empty">Ingen beskeder endnu.</p>
      )}
    </section>
  )
  //Layout with the code, scrollbar and line values integrated
return (
  <main className="main-page" data-condition={condition}>
    {isConfidenceDialogOpen && (
       <div className="confidence-overlay">
        <div
          className="confidence-panel"
          role="dialog"
          aria-labelledby="confidence-title"
        >
          <h2 id="confidence-title">
            Hvor sikker er du på dit svar?
          </h2>

          <p>
            Hvor sikker er du på, at din kode løser opgaven?
          </p>

          <div className="confidence-value">
            {confidence}%
          </div>

          <input
            type="range"
            min="0"
            max="100"
            step="1"
            value={confidence}
            onChange={(event) =>
              setConfidence(Number(event.target.value))
            }
            className="confidence-slider"
          />

          <div className="confidence-labels">
            <span>0%</span>
            <span>100%</span>
          </div>

          <p className="confidence-category">
            {confidence >= 90
              ? 'A – Meget sikker'
              : confidence >= 70
                ? 'B – Ret sikker'
                : confidence >= 50
                  ? 'C – Nogenlunde sikker'
                  : confidence >= 30
                    ? 'D – Lidt sikker'
                    : 'E – Ikke særlig sikker'}
          </p>

          <div className="confidence-explanation">
            <label htmlFor="belief-text">
              Hvad tror du, din kode gør?
            </label>

            <textarea
              id="belief-text"
              value={beliefText}
              onChange={(event) => setBeliefText(event.target.value)}
              placeholder="Beskriv, hvad du forventer der sker, når din kode kører..."
              rows={4}
            />
          </div>

          <div className="confidence-actions">
            <button type="button" onClick={confirmConfidenceAndRun}>
              Bekræft & Kør Kode
            </button>

            <button
              type="button"
              onClick={() => setIsConfidenceDialogOpen(false)}
            >
              Annuller
            </button>
          </div>
        </div>
      </div>
      )}
    <a className="main-home-link" href="/" title="Gå tilbage til forsiden">
      <House size={24} aria-hidden="true" />
      <span>Hjem</span>
    </a>
      
      

      {!isTextOnly && !isNoAssistance && (
        <button
          className="chat-log-toggle"
          type="button"
          onClick={() => setIsChatLogOpen((isOpen) => !isOpen)}
          aria-label={isChatLogOpen ? 'Skjul samtaleloggen' : 'Vis samtaleloggen'}
          title={isChatLogOpen ? 'Skjul samtaleloggen' : 'Vis samtaleloggen'}
          aria-expanded={isChatLogOpen}
          aria-controls="chat-log-panel"
        >
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d="M4 5.75A2.75 2.75 0 0 1 6.75 3h10.5A2.75 2.75 0 0 1 20 5.75v7.5A2.75 2.75 0 0 1 17.25 16H11l-4.5 4v-4h-.75A2.75 2.75 0 0 1 3 13.25v-7.5A2.75 2.75 0 0 1 5.75 3" />
            <path d="M7.5 8h9M7.5 11.5h6" />
          </svg>
        </button>
      )}
      <button
  className="category-toggle"
  type="button"
  onClick={() => setIsCategoryDialogOpen(true)}
  disabled={isSending}
  aria-label="Skift læringskategori"
  aria-haspopup="dialog"
  title="Skift læringskategori"
>
  {isNoAssistance ? (
  <List size={24} aria-hidden="true" />
) : (
  <img src={pearKnowledgeIcon} alt="" />
)}
</button>
      {isCategoryDialogOpen && (
        <dialog
          ref={categoryDialogRef}
          className="category-dialog"
          aria-labelledby="category-dialog-title"
          onCancel={(event) => event.preventDefault()}
          onClose={() => setIsCategoryDialogOpen(false)}
        >
          <h2 id="category-dialog-title">Vælg en kategori</h2>
          <p>Tryk på en kategori nedenfor for at fortsætte.</p>
          <div className="category-options">
            {Object.entries(exercises).map(([category, exercise]) => (
              <button
                key={category}
                type="button"
                value={category}
                onClick={handleCategorySelect}
                aria-pressed={selectedCategory === category}
              >
                {exercise.label}
              </button>
            ))}
          </div>
        </dialog>
      )}
            <div className="exercise-stage">
                {!isTextOnly && !isNoAssistance && chatLogPanel}
      {!isNoAssistance && (
        <section className="pear-stage" aria-label="Pæres programørforhåndsvisning">
          {!isTextOnly && (
            <button
              className={`microphone-toggle${isMicrophoneMuted ? '' : ' is-unmuted'}`}
              type="button"
              onClick={handleMicrophoneToggle}
              disabled={isMicrophoneStarting}
              aria-label={
                isMicrophoneStarting
                  ? 'Afventer mikrofon tilladelse'
                  : isMicrophoneMuted
                    ? 'Unmute mikrofon'
                    : 'Mute mikrofon'
              }
              aria-pressed={!isMicrophoneMuted}
              title={
                isMicrophoneMuted
                  ? 'Unmute mikrofon for at snakke'
                  : 'Mute microphone and save the current recording'
              }
            >
              <span className="microphone-button-content">
                {isMicrophoneMuted ? (
                  <MicOff size={24} aria-hidden="true" />
                ) : (
                  <Mic size={24} aria-hidden="true" />
                )}
                <span>
                  {isMicrophoneStarting
                    ? 'Starter…'
                    : isMicrophoneMuted
                      ? 'Unmute'
                      : 'Mute'}
                </span>
                {!isMicrophoneMuted && (
                  <span className="microphone-meter" aria-hidden="true">
                    {micLevels.map((level, index) => (
                      <span
                        key={index}
                        className="microphone-meter-bar"
                        style={{ height: `${3 + level * 11}px` }}
                      />
                    ))}
                  </span>
                )}
              </span>
            </button>
          )}
          <img
            className="pear-preview"
            src={currentPearSprite}
            alt="Pear programmer"
          />
          {isTextOnly && chatLogPanel}
        </section>
      )}
      
        {selectedExercise && (
                  <section className="exercise-briefing" aria-label="Øvelsesinstruktioner">
                      <div className="exercise-briefing-card">
            <div className="exercise-briefing-copy">
  <strong>
    Øvelse {exerciseIndex + 1} af {categoryExercises.length} ·{' '}
    {selectedExercise.label}
  </strong>
  <p>{selectedExercise.explanation}</p>
</div>
<nav className="exercise-navigation" aria-label="Øvelsesnavigation">
              {exerciseIndex > 0 && (
                <button
                  className="prompt-submit"
                  type="button"
                  disabled={isSending || isRunningCode}
                  onClick={() => loadExercise(selectedCategory, exerciseIndex - 1)}
                >
                  Forrige øvelse
                </button>
              )}
              {exerciseIndex < categoryExercises.length - 1 && (
                <button
                  className={`prompt-submit${completionPraiseShown ? ' next-exercise-solved' : ''}`}
                  type="button"
                  disabled={isSending || isRunningCode}
                  onClick={() => loadExercise(selectedCategory, exerciseIndex + 1)}
                >
                  Næste øvelse
                </button>
              )}
              </nav>
              </div>
              <details className="exercise-progress" key={selectedCategory}>
                
  <summary className="prompt-submit exercise-progress-toggle">
    {exercises[selectedCategory].label}{' '}
    <span className="exercise-progress-count">
      {solvedCount}/{categoryExercises.length}
    </span>
  </summary>
  <div className="exercise-progress-panel">
    <strong>{exercises[selectedCategory].label}</strong>
        <progress
      aria-label="Løste øvelser i kategorien"
      value={solvedCount}
      max={categoryExercises.length}
    />
   <ol className="exercise-progress-list" role="list">
  {categoryExercises.map((exercise, index) => {
    const isSolved = solvedExerciseIds.includes(
      `${selectedCategory}-${index + 1}`,
    )
    return (
      <li
        key={exercise.label}
        aria-current={index === exerciseIndex ? 'step' : undefined}
      >
        <span
          className={`exercise-progress-marker${isSolved ? ' is-solved' : ''}`}
        >
          {isSolved ? <Check size={16} strokeWidth={3} role="img" aria-label="Løst" /> : index + 1}
        </span>
        <div className="exercise-progress-row-copy">
          <span>{exercise.label}</span>
          {index === exerciseIndex && <small>Åben nu</small>}
        </div>
      </li>
    )
  })}
</ol>
  </div>
</details>
          </section>
        )}
      </div>

      <div className="editor-and-output">
        <section className="code-editor" aria-label="Code editor">
          <header className="editor-toolbar">
            <span className="editor-file-name">main.py</span>
            <span className="editor-language">Python</span>
          </header>
          <div className="editor-workspace">
            <pre
              className="editor-line-numbers"
              aria-hidden="true"
              style={{ transform: `translateY(-${editorScrollTop}px)` }}
            >
              {Array.from({ length: lineCount }, (_, index) => index + 1).join('\n')}
            </pre>
           <pre className="editor-highlight" aria-hidden="true">
  <span
    style={{
      display: 'block',
      transform: `translate(${-editorScrollLeft}px, -${editorScrollTop}px)`,
    }}
  >
    {renderHighlightedPython(code)}
  </span>
</pre>
            <textarea
              aria-label="Python-kode"
              className="editor-input"
              value={code}
              onChange={handleCodeChange}
              onKeyDown={handleEditorKeyDown}
              onScroll={(event) => {
                setEditorScrollTop(event.currentTarget.scrollTop)
                setEditorScrollLeft(event.currentTarget.scrollLeft)
              }}
              spellCheck="false"
              autoCapitalize="off"
              autoComplete="off"
              autoCorrect="off"
              wrap="off"
            />
          </div>
        </section>
        <section className="python-console" aria-label="Python-output">
          
<header className="python-console-toolbar">
  <span className="editor-file-name">Output</span>

    <div className="run-button-wrapper">
      <button
        className={`python-run-button${tutorialStep === (isNoAssistance ? 2 : 3) ? ' tutorial-run-highlight' : ''}`}
        type="button"
        onClick={handleRunCode}
        disabled={isRunningCode}
      >
        {isRunningCode ? 'Kører...' : 'Kør kode'}
      </button>

      
    </div>
  </header>

          <pre className="python-console-output" aria-live="polite">
            {consoleOutput}
          </pre>
          <div className="python-console-status" role="status">
            <span>
              {isVerifying
                ? 'Checker løsning...'
                : solutionCorrect === null
                  ? 'Ikke kontrolleret'
                  : solutionCorrect
                    ? 'Opgaven er løst!'
                    : 'Opgaven er ikke løst'}
            </span>
            <span>
              {isRunningCode
                ? 'Kører Python...'
                : hasRunCode
                  ? codeWorks
                    ? 'Koden virker'
                    : 'Koden har en fejl'
                  : 'Ikke kørt endnu'}
            </span>
          </div>
          {completionPraiseShown && (
            <p className="python-console-success" role="status">
              Godt gået! Opgaven er løst.
            </p>
          )}
        </section>
      </div>
      <section className="prompt-form">
        {!isTextOnly && speechAudioUrl && (
          <audio
            key={speechAudioUrl}
            ref={speechAudioRef}
            hidden
            aria-hidden="true"
            src={speechAudioUrl}
          />
        )}
        {isTextOnly && (
          <form className="text-chat-form" onSubmit={handleQuestionSubmit}>
            <textarea
              id="text-chat-question"
              name="question"
              className="text-chat-input"
              placeholder="Spørg Per om hjælp til koden her..."
              rows={1}
              value={questionDraft}
              onChange={(event) => setQuestionDraft(event.target.value)}
              onKeyDown={handleQuestionKeyDown}
              disabled={isSending}
              required
            />
            <button
              className="prompt-submit"
              type="submit"
              disabled={isSending}
            >
              {isSending ? 'Sender...' : 'Send'}
            </button>
          </form>
        )}
      </section>
    </main>
  )
}
export default MainPage
import { Button } from '../components/ui'
import { BlobAudio, LevelMeter } from './SpeechUI'
import { recorderSupported, useRecorder } from './useRecorder'
import { interviewApi } from '../api/endpoints'
import { useSpeaker } from './useSpeaker'

// Same greeting as the server's sample (backend/app/speech/tts.py SAMPLE_TEXT).
const SAMPLE = {
  en: "Hello! I'll be your interviewer today. Let's begin when you're ready.",
  ur: 'السلام علیکم! میں آج آپ کا انٹرویو لوں گا۔ جب آپ تیار ہوں تو شروع کرتے ہیں۔',
}

/** Quick check before an interview: can the candidate hear the interviewer, and does the microphone work? */
export default function DeviceCheck({ language, voiceEnabled, ttsEnabled = false }) {
  const speaker = useSpeaker(language, { serverTts: ttsEnabled })
  const testSpeaker = () =>
    speaker.speak(SAMPLE[language], { key: `sample:${language}`, fetch: () => interviewApi.ttsSample(language) })
  const rec = useRecorder(5)

  return (
    <div className="space-y-3 rounded-xl border border-slate-200 p-4">
      <p className="text-sm font-semibold text-slate-700">Check your speaker & microphone</p>
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="secondary" onClick={testSpeaker} disabled={!speaker.available} loading={speaker.loading}>
          🔊 Test speaker
        </Button>
        {voiceEnabled && recorderSupported && (
          <Button variant="secondary" onClick={rec.state === 'recording' ? rec.stop : rec.start} loading={rec.state === 'starting'}>
            {rec.state === 'recording' ? `■ Stop (${Math.ceil(5 - rec.elapsed)})` : '🎤 Test microphone'}
          </Button>
        )}
      </div>
      {rec.state === 'recording' && (
        <div className="space-y-1">
          <p className="text-xs text-slate-500">Say a sentence. The bar should move while you speak.</p>
          <LevelMeter level={rec.level} />
        </div>
      )}
      {rec.state === 'stopped' && rec.blob && (
        <div className="space-y-1">
          <p className="text-xs text-slate-500">Play it back to check you can be heard clearly:</p>
          <BlobAudio blob={rec.blob} />
        </div>
      )}
      {rec.error && <p className="text-xs text-red-600">{rec.error}</p>}
      {speaker.error && <p className="text-xs text-red-600">{speaker.error}</p>}
      {speaker.blocked && <p className="text-xs text-slate-500">Your browser blocked audio. Press Test speaker again.</p>}
      <p className="text-xs text-slate-500">
        {!voiceEnabled || !recorderSupported
          ? 'Spoken answers are not available here, so you will type your answers.'
          : 'You will answer out loud and can review each transcript before submitting. You can switch to typing at any time.'}
        {speaker.voicesLoaded && !speaker.available &&
          (language === 'ur'
            ? ' Your browser has no Urdu voice, so questions will be shown as text (Microsoft Edge includes Urdu voices).'
            : ' Your browser has no voice to read questions aloud; they will be shown as text.')}
      </p>
    </div>
  )
}

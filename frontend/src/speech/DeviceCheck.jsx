import { useState } from 'react'
import { Button } from '../components/ui'
import { useFaceTracker } from '../vision/useFaceTracker'
import { CameraView } from '../vision/VisionUI'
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
/** Camera test + eye-contact calibration ("look at the camera"), used before an interview with facial analysis. */
function CameraCheck() {
  const [on, setOn] = useState(false)
  const cam = useFaceTracker({ enabled: on })
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="secondary" onClick={() => setOn((v) => !v)} loading={cam.state === 'starting'}>
          {on ? '■ Stop camera' : '📷 Test camera'}
        </Button>
        {cam.state === 'running' && (
          <Button variant="secondary" onClick={cam.calibrate} loading={cam.calibrating} disabled={!cam.live.face}>
            🎯 {cam.calibrated ? 'Recalibrate eye contact' : 'Calibrate eye contact'}
          </Button>
        )}
      </div>
      {on && cam.state !== 'error' && (
        <div className="flex items-start gap-3">
          <CameraView stream={cam.stream} className="h-28 w-36" />
          <div className="space-y-1 text-xs">
            {cam.state === 'running' ? (
              <>
                <p className={cam.live.face ? 'font-medium text-emerald-700' : 'font-medium text-amber-700'}>
                  {cam.live.face ? '✓ Face detected' : 'No face detected. Sit in front of the camera with your face well lit.'}
                </p>
                {cam.live.face && <p className="text-slate-500">{cam.live.eye ? '✓ Looking at the camera' : 'Not looking at the camera'}</p>}
                <p className="text-slate-500">Tracking at {cam.live.fps} fps</p>
                <p className="text-slate-500">
                  {cam.calibrating
                    ? 'Look straight at the camera for 3 seconds…'
                    : cam.calibrated
                      ? 'Eye contact is calibrated.'
                      : 'Look straight at your camera and press Calibrate, so eye contact is measured accurately.'}
                </p>
              </>
            ) : (
              <p className="text-slate-500">Starting the camera and face tracking…</p>
            )}
          </div>
        </div>
      )}
      {cam.error && <p className="text-xs text-red-600">{cam.error}</p>}
    </div>
  )
}

export default function DeviceCheck({ language, voiceEnabled, ttsEnabled = false, cameraEnabled = false }) {
  const speaker = useSpeaker(language, { serverTts: ttsEnabled })
  const testSpeaker = () =>
    speaker.speak(SAMPLE[language], { key: `sample:${language}`, fetch: () => interviewApi.ttsSample(language) })
  const rec = useRecorder(5)

  return (
    <div className="space-y-3 rounded-xl border border-slate-200 p-4">
      <p className="text-sm font-semibold text-slate-700">
        Check your speaker{cameraEnabled ? ', microphone & camera' : ' & microphone'}
      </p>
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
      {cameraEnabled && <CameraCheck />}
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

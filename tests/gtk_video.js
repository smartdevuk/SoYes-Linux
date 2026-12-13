// Native GTK test profile only. Use the actual packaged worklet and encoder
// on a generated video, without opening a relay or addressing any speaker.
;(async () => {
  const bytes = Uint8Array.from(atob('__MOVIE__'), c => c.charCodeAt(0))
  const src = URL.createObjectURL(new Blob([bytes], {type: 'video/mp4'}))
  const audio = new Audio()
  const video = document.createElement('video')
  video.muted = true
  const fail = reason => { window.videoCheck = 'Failed: ' + reason }
  audio.onerror = () => fail('soundtrack ' + audio.error?.message)
  video.onerror = () => fail('picture ' + video.error?.message)
  audio.src = video.src = src
  const context = new AudioContext({ sampleRate: 44100 })
  window.videoCheck = 'Audio context'
  await context.resume()
  window.videoCheck = 'Worklet'
  await context.audioWorklet.addModule('/film-tap.js')
  const tap = new AudioWorkletNode(context, 'soyes-soundtrack', {
    outputChannelCount: [2], channelCount: 2, channelCountMode: 'explicit'
  })
  const encoder = new Worker('/film-worker.js')
  encoder.onerror = e => fail(e.message)
  const source = context.createMediaElementSource(audio)
  window.videoCheck = 'Encoder'
  encoder.onmessage = async ({data}) => {
    if (data === 'ready') {
      window.videoCheck = 'Decoding MP4'
      source.connect(tap)
      tap.connect(context.destination)
      try { await Promise.all([video.play(), audio.play()]) } catch (e) { fail(e.message) }
    } else if (data.length > 1500 && video.videoWidth && video.currentTime > 0.2) {
      audio.pause()
      video.pause()
      tap.disconnect()
      encoder.terminate()
      context.close()
      URL.revokeObjectURL(src)
      window.videoCheck = 'PASS'
    }
  }
  tap.port.onmessage = ({data}) => {
    if (data[0].some(v => Math.abs(v) > 600)) {
      window.videoCheck = 'Encoding MP3'
      encoder.postMessage(data,[data[0].buffer, data[1].buffer])
    }
  }
  encoder.postMessage({rate: context.sampleRate})
})().catch(e => { window.videoCheck = e.toString() })

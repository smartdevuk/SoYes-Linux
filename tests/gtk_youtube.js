// Injected only in the disposable GTK test session on a fresh app load.
// All control responses and the thumbnail are local. Use the packaged MP4,
// native WebKit decoding, real media cursors, worklet and MP3 encoder.
;(() => {
  const one = (q) => document.querySelector(q)
  let pushes = 0, opened = 0, released = false
  const rooms = [{id:'lab', name:'Studio', coordinator:'lab', online:true, volume:15}]
  const responses = {
    load: {last:'lab', webPictureDelay:{lab:5400}},
    rooms, discover: rooms, queue:{items:[], total:0}, browse:{items:[], total:0},
    status:{item:{}, state:'STOPPED', duration:0, position:0, volume:15},
    'catalog.status':{roots:[]}, 'catalog.list':{items:[],total:0},
    stations:[], podcasts:[], episodes:{items:[],total:0}
  }
  const get = window.fetch.bind(window)
  const clip = get('/timing.mp4').then(r=>r.blob()).then(b=>URL.createObjectURL(b))
  window.fetch = async (path, opts) => {
    if (!path.startsWith('/api/')) return get(path, opts)
    const op = path.slice(5)
    const input = JSON.parse(opts.body)
    let data = responses[op] || {}
    if (op === 'film.youtube') {
      data = input.query === 'Test video'
        ? {videos:[{id:'abcdefghijk',title:'Timing clip',author:'SoYes',duration:'0:20'}]}
        : {movie:{id:'abcdefghijk',key:'fixture',name:'Timing clip',quality:'720p',start:3}}
    }
    if (op === 'film.open') { opened++; data = {id:'test'} }
    if (op === 'film.push') {
      if (input.audio.length > 300) pushes++
      data = {id:'test',ready:true}
    }
    if (op === 'film.releaseVideo') released = true
    return new Response(JSON.stringify(data), {headers:{'Content-Type':'application/json'}})
  }
  const setAttr = Element.prototype.setAttribute
  Element.prototype.setAttribute = function(k,v) {
    if (k === 'src' && String(v).startsWith('https://i.ytimg.com/')) v = '/night.webp'
    return setAttr.call(this,k,v)
  }
  const wait = async (label, fn) => {
    window.videoCheck = 'YouTube ' + label
    for (let i=0; i<200; i++) {
      const error = one('.videoError,[role=alert]')
      if (error?.textContent) throw Error(error.textContent)
      const v = fn()
      if (v) return v
      await new Promise(done=>setTimeout(done,60))
    }
    throw Error(label + ' ' + document.body.innerText.slice(-350))
  }
  window.addEventListener('DOMContentLoaded', async () => {
    try {
      const url = await clip
      const src = Object.getOwnPropertyDescriptor(HTMLMediaElement.prototype,'src')
      Object.defineProperty(HTMLMediaElement.prototype,'src',{...src,set(v){
        return src.set.call(this, v.startsWith('/movie/fixture/') ? url : v)
      }})
      ;(await wait('tab',()=>one('button[title=Video]'))).click()
      const q = await wait('search',()=>one('.onlineSource input'))
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(q,'Test video')
      q.dispatchEvent(new Event('input',{bubbles:true}))
      ;(await wait('submit',()=>one('.videoSearch .primary:enabled'))).click()
      ;(await wait('result',()=>one('.ytChoice'))).click()
      const play = await wait('confirm',()=>one('.videoSync .cue .primary:enabled'))
      if (!play.innerText.includes('Studio') || opened || one('iframe')) throw Error('Unexpected player')
      // Confirm from the GTK view after the control is visible, as with
      // the earlier local-playback checks. Loading never changes a room.
      window.videoCheck = 'Confirm room'
      for (let i=0; i<100 && !one('.moviePlay'); i++) await new Promise(done=>setTimeout(done,50))
      const v = one('.videoSync video')
      const seconds = ()=>Number(one('.syncDial.counting .syncReadout span')?.textContent)
      await wait('picture countdown',()=>seconds()>4 && seconds()<=5.4 && v.paused)
      await wait('decoded picture and sound',()=> v?.videoWidth && v.currentTime>4 && pushes>5)
      if (one('.syncDial.counting') || one('.syncAdjust input').max!=='7000') throw Error('Delay')
      one('.moviePlay').click()
      await wait('paused',()=>one('.moviePlay')?.textContent.trim()==='Play')
      v.dispatchEvent(new KeyboardEvent('keydown',{key:'5',bubbles:true,cancelable:true}))
      await wait('seek',()=>!v.seeking && Math.abs(v.currentTime-v.duration/2)<.25)
      one('.syncAdjust .btn').click()
      await wait('measure',()=>one('.cue h2')?.textContent.includes('Measure'))
      one('.videoSync [aria-label="Close video"]').click()
      await wait('release',()=>released && !one('.videoSync') && one('.ytChoice'))
      URL.revokeObjectURL(url)
      window.videoCheck = 'ONLINE PASS'
    } catch(e) {window.videoCheck = 'Failed: '+e}
  })
})()

import { createGeometry, drawScene } from './starEffects'

export function mountSky(stage, canvas, buttons, state, modules, preferences) {
  const ctx = canvas.getContext('2d')
  if (!ctx) {
    for (const {kind,angle} of modules) {
      const label = buttons[kind]
      label.style.left = 50 + 31 * Math.cos(angle) + '%'
      label.style.top = 50 + 32 * Math.sin(angle) + '%'
      label.style.translate = '-50% -50%'
    }
    return {resume(){},dispose(){},update(){},scan(){},transition(){}}
  }
  const {sin,cos,min,max,abs}=Math
  const clamp=(value,a,b)=>max(a,min(b,value))
  const star=createGeometry(modules)
  const points=new Map()
  const controller=new AbortController()
  const listen=(el,type,fn,opts={})=>el.addEventListener(type,fn,{signal:controller.signal,...opts})
  const motion=()=>!preferences.paused&&!preferences.reduced
  let w,h,time=0,last=0,frame=0,hovered='',flight=null
  const bottomGap=()=>w<=760?208:w<=980?226:183
  function project(cx,cy,prog){
    // 保持模块标签可点，星核自转与用户手动调整的轨道分开计算。
    const narrow=w<=760
    const radiusX=min((narrow?w*.36:w<1030?w*.30:288)*state.zoom,w*.4)
    const radiusY=min((narrow?145:177)*state.zoom,cy-(narrow?132:124),h-bottomGap()-cy-(narrow?52:68))
    const rx=radiusX*(1-abs(state.pitch)*.08)
    const ry=max(78,radiusY)*(1-abs(state.pitch)*.15)
    return star.satClouds.map(sat=>{
      const kind=sat.cat.kind
      const a=sat.cat.angle+state.yaw*.6
      const depth=1+sin(2*a)*.065+sin(a)*state.pitch*.1
      let sx=cx+rx*cos(a)*depth,sy=cy+ry*sin(a)*depth
      const dest=flight?.targets[kind]
      if(dest){
        sx+=(dest.x-sx)*prog
        sy+=(dest.y-sy)*prog
      }
      points.set(kind,{x:sx,y:sy})
      return {sat,sx,sy}
    })
  }
  function draw(t){
    if(!w||!h||!stage.isConnected)return
    let prog=0
    if(flight){
      const k=min(1,(performance.now()-flight.start)/flight.duration)
      const eased=k<.5?4*k*k*k:1-(-2*k+2)**3/2
      prog=flight.reverse?1-eased:eased
      if(k===1&&flight.reverse)flight=null
    }
    const narrow=w<=760
    const baseX=w/2,baseY=min(h*.45,(h-bottomGap()+(narrow?82:62))/2)
    const scale=min(1,w/640,(h-242)/460)*state.zoom
    const cx=baseX+((flight?.x??baseX)-baseX)*prog
    const cy=baseY+((flight?.y??baseY)-baseY)*prog
    const satProj=project(baseX,baseY,prog)
    const focus=state.focus
    star.hoverCatId=hovered||focus
    ctx.clearRect(0,0,w,h)
    drawScene(ctx,star,{
      t,w,h,cx,cy,prog,rx:.14+state.pitch,ry:state.yaw+t*.00013,
      coreScale:scale*(1-prog)+.40*prog,theme:preferences.theme,fx:preferences.fx,focus,
    },satProj)
    stage.style.setProperty('--center-y',baseY+'px')
    const peers=new Set()
    if(star.hoverCatId)for(const {aId,bId} of star.crossArcs){
      if(aId===star.hoverCatId)peers.add(bId)
      if(bId===star.hoverCatId)peers.add(aId)
    }
    for(const {sat,sx,sy} of satProj){
      const kind=sat.cat.kind
      const el=buttons[kind]
      const width=el.offsetWidth,height=el.offsetHeight
      const top=sy<baseY-70 && abs(sx-baseX)<width*.84 ? sy-height-15 : sy+(narrow?13:16)
      const left=clamp(sx-width/2,6,w-width-6)
      el.style.translate=left+'px '+clamp(top,narrow?90:65,h-height-bottomGap())+'px'
      el.classList.toggle('dim',Boolean(focus&&focus!==kind))
      el.classList.toggle('resonant',peers.has(kind))
    }
  }
  function transition(tree,reverse){
    if(!tree||!motion())return
    const rect=stage.getBoundingClientRect()
    function center(el){
      const r=el.getBoundingClientRect()
      return {x:r.x+r.width/2-rect.x,y:r.y+r.height/2-rect.y}
    }
    const targets={}
    for(const card of tree.querySelectorAll('[data-card]'))targets[card.dataset.card]=center(card)
    flight={...center(tree.querySelector('.tinyOrb')),targets,start:performance.now(),duration:reverse?460:420,reverse}
    resume()
  }
  function update(arcs,added=[]){
    star.crossArcs=arcs
    if(motion())for(const catId of added)star.beams.push({catId,start:time,dur:540})
    draw(time)
  }
  function scan(){
    if(motion())star.scanWave={start:time,dur:1150}
  }
  function resize() {
    w=stage.clientWidth;h=stage.clientHeight
    const dpr=min(devicePixelRatio||1,2)
    canvas.width=Math.round(w*dpr);canvas.height=Math.round(h*dpr)
    ctx.setTransform(dpr,0,0,dpr,0,0)
    draw(time)
  }
  function animate(now) {
    if(now-last>=32){
      time+=min(now-last,55)
      last=now
      draw(time)
    }
    frame=requestAnimationFrame(animate)
  }
  function resume() {
    cancelAnimationFrame(frame)
    if(!motion()){
      star.trail.length=star.beams.length=star.shockwaves.length=0
      star.scanWave=null
      star.mouse.active=false
      flight=null
    }
    draw(time)
    if(!document.hidden && motion())frame=requestAnimationFrame(animate)
  }
  const pointers=new Map()
  let pinch=0
  const distance=()=>{
    const [a,b]=pointers.values()
    return Math.hypot(a.x-b.x,a.y-b.y)
  }
  let start=null
  listen(canvas,'pointerdown',e=>{
    start=pointers.size ? null : e
    canvas.setPointerCapture(e.pointerId)
    pointers.set(e.pointerId,e)
    if(pointers.size===2)pinch=distance()
  })
  listen(canvas,'pointerleave',()=>{star.mouse.active=false})
  listen(canvas,'pointermove',e=>{
    if(!pointers.size&&motion()){
      star.mouse={active:true,x:e.offsetX,y:e.offsetY}
      star.trail.push({x:e.offsetX,y:e.offsetY,life:1,r:1.6+Math.random()*1.2})
      if(star.trail.length>26)star.trail.shift()
    }
    const old=pointers.get(e.pointerId)
    if(!old)return
    if(start && Math.hypot(start.x-e.x,start.y-e.y)>6)start=null
    pointers.set(e.pointerId,e)
    if(pointers.size===2){
      const next=distance()
      state.zoom=clamp(state.zoom*next/max(1,pinch),.76,1.18)
      pinch=next
    }else{
      state.yaw+=(e.x-old.x)*.006
      state.pitch=clamp(state.pitch+(e.y-old.y)*.005,-.75,.75)
    }
    draw(time)
  })
  listen(canvas,'pointerup',e=>{
    if(!start)return
    for(const [kind,point] of points){
      if(Math.hypot(e.offsetX-point.x,e.offsetY-point.y)<28){
        buttons[kind]?.click()
        break
      }
    }
  })
  listen(canvas,'lostpointercapture',e=>pointers.delete(e.pointerId))
  listen(canvas,'wheel',e=>{
    e.preventDefault()
    state.zoom=clamp(state.zoom-e.deltaY*.001,.76,1.18)
    draw(time)
  },{passive:false})
  listen(canvas,'dblclick',()=>{state.zoom=1;state.pitch=state.yaw=0;draw(time)})
  for(const button of Object.values(buttons)){
    for(const type of ['pointerenter','focus'])listen(button,type,()=>{hovered=button.dataset.kind;draw(time)})
    for(const type of ['pointerleave','blur'])listen(button,type,()=>{hovered='';draw(time)})
  }
  const observer=new ResizeObserver(resize)
  observer.observe(stage)
  listen(document,'visibilitychange',resume)
  resize()
  resume()
  return {transition,update,scan,resume,dispose(){cancelAnimationFrame(frame);observer.disconnect();controller.abort()}}
}

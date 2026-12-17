// 离线版从内存中的脱敏模块重建索引，写操作仍由各模块模拟。
export function demoGraph(assets, library, flows, bindings, synced, mcp, globalPrompts, shared) {
  const nodes=[], edges=[], errors=[]
  const ids=new Set(assets.map(a=>a.id))
  const edge=(source,target,kind,version=null)=>{
    const missing=!ids.has(target)
    if(edges.some(e=>e.source===source&&e.target===target&&e.kind===kind))return
    const mismatch=kind==='requires'&&version&&!assets.find(a=>a.id===target)?.versions.some(v=>v.version===version)
    edges.push({source,target,kind,version,issue:missing?'missing':mismatch?'version':''})
  }
  nodes.push({id:'module/registry',kind:'module',name:'Registry',count:assets.length,link:'/registry'})
  const groups=new Map()
  for(const kind of ['core','project','skill','tool','workflow','adapter']){
    edges.push({kind:'member',source:'module/registry',target:'module/'+kind,issue:''})
    nodes.push({id:'module/'+kind,kind:'module',name:kind,count:assets.filter(a=>a.kind===kind).length})
  }
  for(const a of assets){
    const [kind,name,projectSkill]=a.id.split('/')
    const n={id:a.id,name:a.name,kind,registered:!!a.revision,version:a.versions.at(-1)?.version,
      link:a.link||'/registry?asset='+encodeURIComponent(a.id)}
    nodes.push(n)
    edge('module/'+kind,a.id,'member')
    for(const dep of a.requires)edge(a.id,dep.id,'requires',dep.version)
    if(kind==='adapter')n.bound=!!bindings[name]
    if(kind==='skill'&&projectSkill)edge('project/'+name,a.id,'project')
    if(kind==='skill'&&!projectSkill){
      const note=library.notes?.[name]||{}
      Object.assign(n,{mine:note.mine,category:note.category,subcategory:note.subcategory,project:note.project,
        uses:library.usage?.[name]?.count||0,update:!!library.updates[name]})
      n.repo=library.packages[name]?.repo?.toLowerCase()
      if(n.repo){
        if(!groups.has(n.repo))groups.set(n.repo,{id:'repo/'+n.repo,kind:'repo',name:n.repo,count:0,pending:0,
          link:'/skills?repo='+encodeURIComponent(n.repo)})
        const r=groups.get(n.repo)
        r.count++
        if(n.update)r.pending++
        edge(r.id,n.id,'source')
      }
      for(const client of Object.keys(bindings)){
        if(shared[name]?.clients?.[client]?.enabled??synced[client]?.includes(name))edge('adapter/'+client,n.id,'enabled')
      }
    }
  }
  for(const group of groups.values()){
    nodes.push(group)
    edges.push({kind:'member',source:'module/skill',target:group.id,issue:''})
  }
  for(const flow of flows)for(const step of flow.steps)for(const ref of step.references)
    edge('workflow/'+flow.id,ref.kind+'/'+ref.id,'step')
  for(const [client,entries] of Object.entries(mcp))for(const name of entries)
    edge('adapter/'+client,'tool/'+name,'enabled')
  for(const [client,entry] of Object.entries(globalPrompts))
    edge('adapter/'+client,'core/'+entry.template,'applied',entry.version)
  return {nodes,edges,errors,stats:{assets:assets.length,relations:edges.filter(e=>e.kind!=='member').length,
    issues:new Set(edges.filter(e=>e.issue).map(e=>e.source)).size,updates:nodes.filter(n=>n.update).length}}
}

export const modules = [
  ['core','提示词','Prompts','#bd8cff',-90,'/core'],
  ['project','项目','Projects','#47dbe7',-150,'/projects'],
  ['skill','技能','Skills','#66a5ff',-30,'/skills'],
  ['tool','MCP','MCP','#ff9c59',150,'/tools'],
  ['workflow','工作流','Workflows','#f88bb7',30,'/workflows'],
  ['adapter','适配器','Adapters','#54dfaf',90,'/adapters'],
].map(([kind,name,en,color,degrees,link])=>({kind,name,en,color,angle:degrees*Math.PI/180,link}))

export const kinds = Object.fromEntries([...modules,
  {kind:'registry',name:'概览',en:'Overview',color:'#ffce7a',link:'/overview'},
  {kind:'repo',name:'来源仓库',en:'Repositories',color:'#80baff',link:'/skills?view=sources'},
].map(m=>[m.kind,m]))

export const relations = {
  source:['仓库来源','#66a5ff'],project:['项目归属','#47dbe7'],enabled:['启用','#54dfaf'],
  applied:['指令生效','#bd8cff'],requires:['登记依赖','#ffce7a'],step:['步骤引用','#f88bb7'],
}
export const rules = {
  multi:'多 Agent 共用技能',updates:'可更新技能',local:'未关联仓库的技能',
  broken:'缺少引用的工作流',live:'已启用 MCP',free:'未登记依赖的资产',
  unlinked:'未连接资产',central:'关联最多的资产',mutual:'双向关联',issues:'待核对资产',all:'全部资产',connected:'有关联的资产',
}
export function queryRule(text) {
  const q=text.trim().toLowerCase()
  if (!q) return ''
  const exact=Object.keys(rules).find(key=>rules[key].toLowerCase()===q)
  if(exact)return exact
  if(/未连接|无关联/.test(q))return 'unlinked'
  if(/关联最多|最核心|高频/.test(q))return 'central'
  if(/双向关联|结构共鸣/.test(q))return 'mutual'
  if(/多个\s*agent|多\s*agent|多端共用/.test(q))return 'multi'
  if(/可.{0,3}更新|待更新/.test(q))return 'updates'
  if(/未关联|没有仓库/.test(q))return 'local'
  if(/缺失|缺少引用/.test(q))return 'broken'
  if(/mcp.*启用|启用.*mcp/.test(q))return 'live'
  if(/没有登记依赖|未登记依赖/.test(q))return 'free'
  return ''
}
export function indexGraph(data) {
  const byId=new Map(data.nodes.map(n=>[n.id,n]))
  const items=data.nodes.filter(n=>n.kind!=='module')
  const edges=new Map()
  const arcs=new Map()
  const pairs=new Map()
  const mutual=new Set()
  const degree=new Map()
  let mutualCount=0
  const issues=new Set(items.filter(n=>n.conflict).map(n=>n.id))
  for(const edge of data.edges){
    if(edge.kind==='member') continue
    if(['missing','version'].includes(edge.issue))issues.add(edge.source)
    const a=byId.get(edge.source),b=byId.get(edge.target)
    if(a&&b&&a!==b&&!edge.issue){
      // 只统计真实且可解析的连接，同一对资产的往返只计一次。
      const pair=[a.id,b.id].sort().join('\n')
      const direction=pairs.get(pair)
      if(!direction){
        pairs.set(pair,a.id)
        for(const n of [a,b])degree.set(n.id,(degree.get(n.id)||0)+1)
      }else if(direction!==a.id&&direction!==true){
        pairs.set(pair,true)
        mutual.add(a.id)
        mutual.add(b.id)
        mutualCount++
      }
      const aIdx=modules.findIndex(m=>m.kind===a.kind),bIdx=modules.findIndex(m=>m.kind===b.kind)
      if(aIdx>=0&&bIdx>=0&&aIdx!==bIdx){
        const key=[aIdx,bIdx].sort().join('/')
        if(!arcs.has(key))arcs.set(key,{aIdx,bIdx,aId:a.kind,bId:b.kind,weight:0})
        arcs.get(key).weight++
      }
    }
    for(const key of [edge.source,edge.target]){
      if(!edges.has(key))edges.set(key,[])
      edges.get(key).push(edge)
    }
  }
  function links(node){return edges.get(node.id)||[]}
  function enabledCount(node){return links(node).filter(e=>e.kind==='enabled'&&e.target===node.id).length}
  function match(n,query,rule){
    const connected=links(n)
    switch(rule){
      case 'central':return n.kind!=='repo'&&degree.has(n.id)
      case 'unlinked':return n.kind!=='repo'&&!degree.has(n.id)
      case 'mutual':return n.kind!=='repo'&&mutual.has(n.id)
      case 'all':return n.kind!=='repo'
      case 'issues':return issues.has(n.id)
      case 'multi':return n.kind==='skill'&&enabledCount(n)>1
      case 'updates':return n.update
      case 'local':return n.kind==='skill'&&!n.repo
      case 'broken':return n.kind==='workflow'&&connected.some(e=>e.source===n.id&&e.issue==='missing')
      case 'live':return n.kind==='tool'&&enabledCount(n)>0
      case 'free':return n.kind!=='repo'&&!connected.some(e=>e.kind==='requires'&&e.source===n.id)
      case 'connected':return n.kind!=='repo'&&connected.length>0
      default:return [n.name,n.alias,n.id,n.project,n.repo,n.category,n.subcategory,kinds[n.kind]?.name]
        .some(value=>value?.toLowerCase().includes(query.trim().toLowerCase()))
    }
  }
  // 状态按资产去重。一个服务在多个客户端启用时只算一个服务。
  const summaries={}
  for(const {kind} of modules){
    const rows=items.filter(n=>n.kind===kind)
    const warnings=rows.filter(n=>issues.has(n.id)).length
    const linked=(n,type)=>links(n).some(e=>!e.issue&&e.kind===type&&e.target===n.id)
    let text=''
    if(warnings)text=warnings+' 待核对'
    else if(kind==='skill')text=items.filter(n=>n.kind==='repo').length+' 仓库'
    else if(kind==='tool')text=rows.filter(n=>linked(n,'enabled')).length+' 已启用'
    else if(kind==='adapter'&&rows.some(n=>n.bound!=null))text=rows.filter(n=>n.bound).length+' 已绑定'
    else if(kind==='core')text=rows.filter(n=>linked(n,'applied')).length+' 已生效'
    else if(kind==='workflow'||kind==='project'){
      const type=kind==='workflow'?'step':'project'
      const total=rows.reduce((sum,n)=>sum+links(n).filter(e=>!e.issue&&e.kind===type&&e.source===n.id).length,0)
      if(total)text=total+(kind==='workflow'?' 引用':' 技能')
    }
    summaries[kind]={text,warnings}
  }
  const unlinked=items.filter(n=>match(n,'','unlinked')).length
  return {byId,items,links,match,issues,summaries,arcs:[...arcs.values()],degree,unlinked,mutualCount}
}

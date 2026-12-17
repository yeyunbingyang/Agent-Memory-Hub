import test from 'node:test'
import assert from 'node:assert/strict'
import { indexGraph, queryRule } from '../app/frontend/src/graphIndex.js'

const ids=['module/skill','skill/alpha','skill/beta','tool/alpha','workflow/check','adapter/a','adapter/b','repo/owner/kit']
const nodes=ids.map(id=>({id,name:id.split('/').at(-1),kind:id.split('/')[0]}))
Object.assign(nodes[1],{repo:'owner/kit',update:true})
const edges=[
  ['module/skill','skill/alpha','member'],
  ['adapter/a','skill/alpha','enabled'],['adapter/b','skill/alpha','enabled'],
  ['adapter/a','tool/alpha','enabled'],['workflow/check','tool/lost','step','missing'],
  ['workflow/check','skill/alpha','step'],['skill/beta','tool/alpha','requires'],
  ['repo/owner/kit','skill/alpha','source'],
].map(([source,target,kind,issue])=>({source,target,kind,issue}))
const graph=indexGraph({nodes,edges})
const search=q=>graph.items.filter(n=>graph.match(n,q,queryRule(q))).map(n=>n.id)

test('本地查询区分同名对象，只统计有效启用关系和实际登记依赖',()=>{
  assert.deepEqual(search('哪些技能被多个 Agent 使用？'),['skill/alpha'])
  assert.deepEqual(search('哪些技能可以更新？'),['skill/alpha'])
  assert.deepEqual(search('哪些技能尚未关联仓库？'),['skill/beta'])
  assert.deepEqual(search('哪些工作流存在缺失引用？'),['workflow/check'])
  assert.deepEqual(search('哪些 MCP 已启用？'),['tool/alpha'])
  assert.deepEqual(search('哪些资产没有登记依赖？'),['skill/alpha','tool/alpha','workflow/check','adapter/a','adapter/b'])
  assert.deepEqual(search('OWNER/kit'),['skill/alpha','repo/owner/kit'])
})

test('反向定位关联，模块归属不重复计数，未能核对的来源不判为缺失',()=>{
  assert.equal(graph.links(nodes[1]).length,4)
  assert.deepEqual([...graph.issues],['workflow/check'])
  const partial=indexGraph({nodes,edges:edges.map(e=>e.issue?{...e,issue:'unknown'}:e)})
  assert.equal(partial.issues.size,0)
  assert.equal(partial.match(nodes[4],'','broken'),false)
})

test('星云连线合并模块对，重复方向和反向引用不增加相邻资产数',()=>{
  const first={source:'skill/beta',target:'tool/alpha',kind:'requires'}
  const reverse={source:first.target,target:first.source,kind:'requires'}
  const g=indexGraph({nodes,edges:[first,first,reverse,reverse,edges[0],edges[4]]})
  assert.equal(g.arcs.length,1)
  assert.equal(g.arcs[0].aId,'skill')
  assert.equal(g.arcs[0].bId,'tool')
  assert.equal(g.degree.get(first.source),1)
  assert.equal(g.mutualCount,1)
  assert.deepEqual(g.items.filter(n=>g.match(n,'',queryRule('双向关联'))).map(n=>n.id),[first.source,first.target])
  assert.equal(g.unlinked,4)
})

test('未连接和核心资产过滤排除仓库节点、模块归属和缺失端点',()=>{
  const isolated=indexGraph({nodes,edges:edges.filter(e=>e.kind!=='step'||e.issue)})
  assert.deepEqual(isolated.items.filter(n=>isolated.match(n,'',queryRule('未连接资产'))).map(n=>n.id),['workflow/check'])
  assert.deepEqual(search('未连接资产'),[])
  assert.equal(graph.degree.get('skill/alpha'),4)
  assert.equal(graph.unlinked,0)
  assert.equal(graph.mutualCount,0)
  assert.equal(search('关联最多的资产').length,6)
  assert.equal(graph.arcs.find(a=>a.aId==='adapter'&&a.bId==='skill').weight,2)
})

test('星图分区显示真实仓库数、待核对资产数和去重的服务启用数',()=>{
  const current=indexGraph({nodes,edges:[...edges,
    {source:'adapter/b',target:'tool/alpha',kind:'enabled'},
    {source:'workflow/check',target:'skill/lost',kind:'step',issue:'missing'}]})
  assert.equal(current.summaries.workflow.warnings,1)
  assert.equal(current.summaries.tool.text,'1 已启用')
  assert.equal(current.summaries.skill.text,'1 仓库')
  assert.equal(current.summaries.adapter.text,'')
})

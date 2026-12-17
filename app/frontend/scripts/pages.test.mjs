import test from 'node:test'
import assert from 'node:assert/strict'
import { selectProjects } from './pages-data.mjs'

const item = {id:'item-1',label:'项目A',prompt:'公开说明',document:'技术文档',privateField:'隐藏内容'}
test('空名单没有项目',()=>assert.deepEqual(selectProjects([], [item]), []))
test('只保留白名单和公开字段',()=>{
 const result=selectProjects(['item-1'], [item,{id:'item-2',label:'项目B'}])
 assert.deepEqual(result,[{id:'item-1',label:'项目A',prompt:'公开说明',document:'技术文档'}])
})
test('拒绝无效、重复和未知项目',()=>{
 for (const ids of [['../item'],['item-1','item-1'],['unknown'],null]) assert.throws(()=>selectProjects(ids,[item]))
 assert.throws(()=>selectProjects(['item-1'],[item,item]))
})

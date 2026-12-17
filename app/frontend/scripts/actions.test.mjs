import test from 'node:test'
import assert from 'node:assert/strict'
import { actionState } from '../src/pagesActions.js'
test('只读主入口保留，次要操作隐藏，导航和筛选可用', () => {
  for (const title of ['添加项目','新建提示词','＋ 添加 MCP','添加技能']) assert.equal(actionState(title),'disabled')
  for (const title of ['移除项目','更改目录','重新扫描','登记一次使用','编辑','移入回收站','全局启用 3 处']) assert.equal(actionState(title),'hidden')
  for (const title of ['项目','查看说明','搜索技能','我的收藏','按使用次数排序','项目文档']) assert.equal(actionState(title),'visible')
})


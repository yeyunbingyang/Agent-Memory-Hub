import { execFileSync } from 'node:child_process'
import { readFile, writeFile } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'
import { selectProjects } from '../app/frontend/scripts/pages-data.mjs'

const root = new URL('../', import.meta.url)
const target = new URL('runtime/pages-repo/', root)
const git = (...args) => execFileSync('git', ['-C',fileURLToPath(target),...args],{encoding:'utf8'}).trim()
if (git('remote','get-url','origin') !== 'https://github.com/yeyunbingyang/Agent-Memory-Hub.git')
  throw Error('请先按 README 克隆展示仓库')
if (git('status','--porcelain')) throw Error('展示仓库有未提交的修改，请先核对')
const read = path => readFile(new URL(path,root),'utf8')
const config = JSON.parse(await read('app/frontend/pages.json'))
const catalog = selectProjects(config.allow,config.catalog)
// 只同步展示仓库已经跟踪的前端和发布文件，不递归复制工作区。
for (const path of git('ls-files','-z').split('\0').filter(Boolean)) {
  if (!/^app\/frontend\/(src|scripts)\/[\w.-]+$/.test(path) &&
      !['.github/workflows/pages.yml','README.md','app/frontend/pages.json','app/frontend/vite.config.js',
        'app/frontend/package.json','app/frontend/package-lock.json'].includes(path)) continue
  let text = await read(path === 'README.md' ? 'docs/PAGES.md' : path)
  if (path.endsWith('/pages.json')) text = JSON.stringify({allow:config.allow,catalog})+'\n'
  if (path.endsWith('/package.json')) {
    const pkg = JSON.parse(text)
    pkg.scripts = Object.fromEntries(Object.entries(pkg.scripts).filter(([key])=>key.endsWith(':pages')))
    text = JSON.stringify(pkg,null,2)+'\n'
  }
  if (path.endsWith('/package-lock.json')) text = text.replaceAll('https://registry.npmmirror.com/','https://registry.npmjs.org/')
  await writeFile(new URL(path,target),text.replaceAll('\r\n','\n'))
}
console.log(git('diff','--stat'))

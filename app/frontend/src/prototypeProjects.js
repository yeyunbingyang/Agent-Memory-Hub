export const projectSamples = new Map([
  ['sample-project', { id: 'sample-project', label: '示例项目', path: 'D:\\Demo\\Projects\\sample-project',
    skills: [{ name: 'project-review', description: '检查示例项目的交付清单。', source_id: 'agents',
      path: 'project-review/SKILL.md', enabled: true, available: true }], candidates: [] }],
])
export const projectPrompts = new Map([
  ['sample-project', { content: '# 项目约定\n\n提交前运行项目测试。', revision: '1'.repeat(64) }],
])

export const projectDocuments = new Map([['sample-project', '# 示例项目文档\n\n记录项目结构、决策和验收约定。']])

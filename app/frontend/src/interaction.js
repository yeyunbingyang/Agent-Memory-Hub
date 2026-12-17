import { newId } from './prototypeRuntime'

function showDialog(message, copyValue) {
  return new Promise(resolve => {
    const dialog = document.createElement('dialog')
    dialog.className = 'hub-action-dialog'
    const description = document.createElement('p')
    description.id = `action-${newId()}`
    description.textContent = message
    dialog.setAttribute('aria-labelledby', description.id)
    dialog.append(description)
    if (copyValue !== undefined) {
      const input = document.createElement('textarea')
      input.readOnly = true
      input.value = copyValue
      input.setAttribute('aria-label', '可复制内容')
      dialog.append(input)
    }
    const actions = document.createElement('footer')
    for (const [label, value] of copyValue === undefined ? [['取消', 'no'], ['确认', 'yes']] : [['关闭', 'yes']]) {
      const button = document.createElement('button')
      button.type = 'button'
      button.textContent = label
      button.addEventListener('click', () => dialog.close(value))
      actions.append(button)
    }
    dialog.append(actions)
    document.body.append(dialog)
    dialog.addEventListener('close', () => {
      resolve(dialog.returnValue === 'yes')
      dialog.remove()
    }, { once: true })
    dialog.showModal()
    dialog.querySelector('textarea')?.select()
  })
}

export const confirmAction = message => showDialog(message)
export const showExternalAddress = value => showDialog('离线原型中的外部地址', value)

export async function copyText(content, successMessage) {
  try {
    await navigator.clipboard.writeText(content)
    return successMessage
  } catch {
    await showDialog('剪贴板不可用，已选中内容，可手动复制。', content)
    return ''
  }
}

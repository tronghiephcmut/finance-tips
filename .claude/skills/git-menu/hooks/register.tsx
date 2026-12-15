import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

import type { IsOpen } from '../types'

const ACTIONS = [
  ['start', 'Start work'],
  ['changes', 'View changes'],
  ['save', 'Save & push'],
  ['actions', 'GitHub Actions'],
] as const

// pythonw: Windows, no console window. python3: Mac and Linux.
const PYTHONS = ['pythonw', 'python3', 'python']

const isOpen = atom({ plugin: 'git-menu', key: 'isOpen' } as const, false as IsOpen)

// git_menu.py opens its own window and returns at once; every commit is confirmed there.
async function launch($: EngineInterface, action: string) {
  let reason = 'Python not found'
  for (const python of PYTHONS) {
    try {
      const ran = await $.process.run([python, 'git_menu.py', action, '--detach'])
      if (ran.exitCode === 0) {
        return
      }
      reason = ran.stderr.trim().slice(-200) || reason
    } catch {
      // this Python is not installed: try the next one
    }
  }
  $.ui.toast(`Git menu: ${reason}`)
}

export const register: Register = on => {
  // The desktop's footer keeps Text and labelled Buttons only (a Select there is
  // dropped), so the button sits in the footer and its list opens in the band.
  on('ui.render', { component: 'SessionMode' }, async ($, e, next) => {
    const script = await $.fs.stat('git_menu.py').catch(() => null)
    if (!script) {
      return next(e)
    }

    const { Box, Button } = $.ui.resolve(e)
    const label = (await read($, isOpen)) ? 'Git ▴' : 'Git ▾'

    return (
      <Box gap={1}>
        {await next(e)}
        <Button key="git" label={label} onPress={() => update($, isOpen, open => !open)} />
      </Box>
    )
  })

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    if (e.props.hasSurvey || !(await read($, isOpen))) {
      return next(e)
    }

    const { Box, Button } = $.ui.resolve(e)
    const pick = async (action: string) => {
      await update($, isOpen, () => false)
      await launch($, action)
    }

    return (
      <Box flexDirection="column" alignItems="flex-end">
        {ACTIONS.map(([action, label]) => (
          <Button key={action} label={label} onPress={() => pick(action)} />
        ))}
      </Box>
    )
  })
}

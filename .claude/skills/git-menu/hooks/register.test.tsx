import { expect, test } from 'claude-code/testing'

const FOOTER = {
  plugin: 'git-menu',
  component: 'SessionMode',
  surface: 'desktop',
  props: { modes: [] },
} as const

const BAND = {
  plugin: 'git-menu',
  component: 'AbovePrompt',
  surface: 'desktop',
  props: {
    hasSurvey: false,
    isCollapsed: false,
    isWorking: false,
    maxRows: 10,
    bodyColumns: 80,
    scroll: { offset: 0, bodyRows: 9 },
    view: {},
  },
} as const

const ACTIONS = ['start', 'changes', 'save', 'actions']

test('the footer button opens the list, a pick runs its action and closes it', async ($, on) => {
  const ran: string[] = []
  let value = false
  let version = 1
  on('state.get', () => ({ value: { value, version } }) as never)
  on('state.set', (_, e) => {
    value = (e as unknown as { value: boolean }).value
    version += 1
    return { value: { isSet: true, version } } as never
  })
  on('ui.render', ($, e) => {
    const { Text } = $.ui.resolve(e)
    return <Text>engine</Text>
  })
  on('fs.stat', () => ({ value: { kind: 'file', size: 1, mtimeMs: 0 } }) as never)
  on('process.run', (_, e) => {
    const argv = (e as unknown as { argv: string[] }).argv
    if (argv[0] === 'pythonw') throw new Error('ENOENT')
    ran.push(argv.join(' '))
    return { value: { exitCode: 0, stdout: '', stderr: '' } } as never
  })

  for (const action of ACTIONS) {
    const closed = await $.ui.mount(BAND)
    expect(await closed.find({ key: action })).toBeUndefined()
    await closed.unmount()

    const footer = await $.ui.mount(FOOTER)
    await footer.press({ key: 'git' })
    await footer.unmount()
    expect(value).toBe(true)

    const list = await $.ui.mount(BAND)
    await list.press({ key: action })
    await list.unmount()
    expect(value).toBe(false)
  }
  expect(ran.join('|')).toBe(ACTIONS.map(a => `python3 git_menu.py ${a} --detach`).join('|'))
})

test('a project without git_menu.py shows no button', async ($, on) => {
  on('fs.stat', () => { throw new Error('ENOENT') })
  on('ui.render', ($, e) => {
    const { Text } = $.ui.resolve(e)
    return <Text>engine</Text>
  })
  const ui = await $.ui.mount(FOOTER)
  expect(await ui.find({ key: 'git' })).toBeUndefined()
  await ui.unmount()
})

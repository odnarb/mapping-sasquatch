import { useRef, useState } from 'react'
import {
  LuAudioLines, LuCheck, LuChevronDown, LuEllipsis, LuEye, LuFootprints,
  LuHeartPulse, LuOrbit, LuPawPrint, LuWind, LuArrowRight,
} from 'react-icons/lu'
import { answersFor, groups, observations, options, toggleChoice } from './questions'

const icons = {
  Sound: LuAudioLines, Feelings: LuHeartPulse, Lights: LuOrbit, Sight: LuEye, Tracks: LuFootprints,
  Odor: LuWind, Animals: LuPawPrint, Other: LuEllipsis,
}

export function Field({ name, title, row, update, placeholder, lines, hint, inputRef, required, limit = 240 }) {
  const Input = lines ? 'textarea' : 'input'
  return <label className="lr-field">
    <span>{title}{hint && <small>{hint}</small>}</span>
    <Input ref={inputRef} value={row[name] ?? ''} placeholder={placeholder} rows={lines} required={required}
      maxLength={limit} onChange={event => update({ [name]: event.target.value })}/>
  </label>
}

function Choices({ title, values, selected, change, multiple = false, hint }) {
  return <fieldset className="lr-choices">
    <legend>{title}{hint && <small>{hint}</small>}</legend>
    <div>
      {values.map(value => {
        const active = multiple ? !!selected?.includes(value) : selected === value
        return <button type="button" key={value} aria-pressed={active}
          onClick={() => change(multiple ? toggleChoice(selected, value) : active ? '' : value)}>
          {active && <LuCheck aria-hidden/>}{value}
        </button>
      })}
    </div>
  </fieldset>
}

export function Story({ row, update, inputRef }) {
  return <>
    <Field name="account" title="What happened?" hint="Required" row={row} update={update}
      placeholder="Start where it began. What caught your attention? What happened next, and how did it end?"
      inputRef={inputRef} lines={7} limit={50000} required/>
    <small className="lr-help">Please leave out names, contact details and exact addresses.</small>
    <Choices title="Whose account is this?" values={options.perspective} selected={row.perspective}
      change={perspective => update({ perspective })}/>
    {(row.perspective === 'From a record' || row.perspective === 'Told to me' || row.reference) &&
      <Field name="reference" title="Source or reference" row={row} update={update}
        placeholder="How did this story reach you? Include a page or public source if known." limit={1200}/>}
  </>
}

export function Setting({ row, update }) {
  const field = { row, update }
  return <>
    <div className="lr-grid">
      <Field {...field} name="location" title="General area" placeholder="Near Forks, Washington"/>
      <Field {...field} name="when" title="Date and time" placeholder="Fall 2008, around dusk"/>
      <Field {...field} name="duration" title="How long did it last?" placeholder="About five minutes"/>
      <Field {...field} name="distance" title="Closest distance" placeholder="About 30 yards"/>
      <Field {...field} name="activity" title="What were you doing?" placeholder="Walking back to camp"/>
      <Field {...field} name="witnesses" title="Other witnesses" placeholder="Alone, two others, unknown…"/>
    </div>
    <Choices title="Lighting" values={options.lighting} selected={row.lighting} change={lighting => update({ lighting })}/>
    <Choices title="Surroundings" multiple values={options.surroundings} selected={row.surroundings}
      change={surroundings => update({ surroundings })}/>
    <Field {...field} name="conditions" title="Weather and visibility" placeholder="Cloud cover, moonlight, rain, wind, line of sight…" limit={1200}/>
  </>
}

function Detail({ name, row, update, openFeelings }) {
  const { tags, extra, prompt } = groups[name]
  const detail = answersFor(row, name)
  const change = patch => update({
    observations: row.observations.includes(name) ? row.observations : [...row.observations, name],
    details: { ...row.details, [name]: { ...detail, ...patch } },
  })
  const sound = name === 'Sound'
  const felt = detail.tags.includes('Infrasound feeling')
  const mind = detail.tags.includes('Mind-speak')
  return <div className="lr-detail" id={`lr-${name}`}>
    {!!tags.length && <Choices title={sound ? 'What did you hear or feel?' : 'Which descriptions fit?'} multiple
      values={tags} selected={detail.tags} change={tags => change({ tags })}/>}
    {extra && <Choices title={extra.label} values={extra.choices} selected={detail[extra.key]}
      change={value => change({ [extra.key]: value })}/>}
    {(felt || detail.sensation) && <div className="lr-infra">
      <Field name="sensation" title="Describe the sensation" row={detail} update={change}
        placeholder="Describe where you felt it, how strong it was and what came next." lines={3} limit={5000}/>
      <small>This records your impression. A frequency measurement is a separate detail you can include with a recording.</small>
      <button className="ar-link" type="button" onClick={openFeelings}>
        Describe fear, dread or other feelings <LuArrowRight aria-hidden/>
      </button>
    </div>}
    {(mind || detail.message) && <Field title="What words, images or thoughts came to mind?" name="message"
      row={detail} update={change} lines={3} limit={5000} placeholder="Use your own words. Include any uncertainty."/>}
    <Choices title="When did you notice this?" multiple values={options.timing} selected={detail.timing}
      change={timing => change({ timing })}/>
    <Field name="notes" title={name === 'Lights' ? 'What was visible in the area?' : 'In your own words'}
      row={detail} update={change} placeholder={prompt} lines={3} limit={8000}/>
  </div>
}

export function Observations({ row, update }) {
  const [open, setOpen] = useState('')
  const reactions = useRef(null)
  function remove(key) {
    const details = { ...row.details }
    const value = details[key]
    if (value && Object.values(value).some(v => v?.length) &&
      !window.confirm(`Remove “${groups[key].title}” and the details you entered for it?`)) return
    delete details[key]
    update({ details, observations: row.observations.filter(item => item !== key) })
    setOpen('')
  }
  function openFeelings() {
    setOpen('Feelings')
    requestAnimationFrame(() => {
      reactions.current?.focus({ preventScroll: true })
      reactions.current?.scrollIntoView({ block: 'start' })
    })
  }
  return <div className="lr-groups">
    {observations.map(key => {
      const { title, hint } = groups[key]
      const selected = row.observations.includes(key)
      const active = open === key
      const Icon = icons[key]
      const values = answersFor(row, key)
      const summary = [...values.tags, ...values.timing].join(' · ') || values.notes || hint
      return <div className="lr-group" key={key} data-selected={selected}>
        <button className="lr-group-head" type="button" aria-expanded={active} aria-label={title}
          ref={key === 'Feelings' ? reactions : null} onClick={() => setOpen(active ? '' : key)}>
          <Icon aria-hidden/>
          <span><strong>{title}</strong><small>{selected ? summary : hint}</small></span>
          {selected && <LuCheck aria-label="Included"/>}
          <LuChevronDown aria-hidden/>
        </button>
        {active && <>
          <Detail name={key} row={row} update={update} openFeelings={openFeelings}/>
          <div className="lr-done">
            {selected ? <button type="button" className="ar-link" onClick={() => remove(key)}>Remove category</button> :
              <button type="button" className="ar-link" onClick={() => setOpen('')}>Skip</button>}
            <button type="button" className="ar-outline" onClick={() => {
              if (!selected) update({ observations: [...row.observations, key] })
              setOpen('')
            }}>{selected ? 'Done' : 'Include category'} <LuCheck/></button>
          </div>
        </>}
      </div>
    })}
  </div>
}

export function FollowUp({ row, update }) {
  return <>
    <Field name="witnessNotes" title="What did other witnesses notice?" row={row} update={update} lines={2} limit={5000}
      placeholder="What did they describe independently? Did anyone see or hear something different?"/>
    <Field name="aftermath" title="What happened later?" row={row} update={update} lines={2} limit={5000}
      placeholder="Did you return, find anything or notice changes afterward?"/>
    <Field name="alternatives" title="Other explanations you considered" row={row} update={update}
      placeholder="What else might account for what happened?" limit={3000}/>
  </>
}

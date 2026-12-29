import { Link } from 'react-router-dom'
import { stringParam, useUrlState } from 'use-prms'
import { ChangeLog } from '../components/ChangeLog'
import { useTitle } from '../components/bits'
import { inUse } from '../../../src/areas'
import { KIND_PLURAL, STATE_DISTRICTS } from '../../../src/kinds'
import { useAreas, usePeople } from '../lib/api'
import { ENTITY_PLURAL } from '../lib/changes'

export default function ChangesPage() {
  useTitle('Recent changes')
  const [entity, setEntity] = useUrlState('entity', stringParam())
  const [area, setArea] = useUrlState('area', stringParam())
  const [person, setPerson] = useUrlState('person', stringParam())
  const { data: areas } = useAreas()
  const { data: people } = usePeople()
  const who = person && people?.people.find(p => p.id === person)
  return (
    <section>
      <h1>Changes</h1>
      <p className="lede">Every official, seat and district added, removed or corrected, newest first. Each entry links to the edit that made it.</p>
      <div className="controls">
        <label>
          Show{' '}
          <select value={entity ?? ''} onChange={e => setEntity(e.target.value || undefined)}>
            <option value="">everything</option>
            {Object.entries(ENTITY_PLURAL).map(([k, label]) => <option key={k} value={k}>{label}</option>)}
          </select>
        </label>
        <label>
          in{' '}
          <select value={area ?? ''} onChange={e => setArea(e.target.value || undefined)}>
            <option value="">all places</option>
            {areas?.areas.filter(a => ['county', 'muni'].includes(a.kind)).map(a => <option key={a.id} value={a.id}>{a.name}</option>)}
            {STATE_DISTRICTS.map(kind => (
              <optgroup key={kind} label={KIND_PLURAL[kind]}>
                {areas?.areas.filter(a => a.kind === kind && inUse(a))
                  .toSorted((a, b) => a.name.localeCompare(b.name, 'en', { numeric: true }))
                  .map(a => <option key={a.id} value={a.id}>{a.name.replace(/^.* (?=District )/, '')}</option>)}
              </optgroup>
            ))}
          </select>
        </label>
        {person && (
          <span>
            about {who ? <Link to={`/people/${who.id}`}>{who.name}</Link> : person}
            {' '}<button type="button" onClick={() => setPerson(undefined)}>Clear</button>
          </span>
        )}
      </div>
      <ChangeLog filter={{ entity, area, person }} />
    </section>
  )
}

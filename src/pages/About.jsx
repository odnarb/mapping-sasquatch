import { Link } from 'react-router'
import { LuArrowRight } from 'react-icons/lu'
import SupportLinks from '../atlas/SupportLinks'
import mountains from '../atlas/art/olympic.png'

export default function About() {
  return <article className="project-story">
    <header className="project-spread">
      <div>
        <h1>Mapping <br/>Sasquatch</h1>
        <p>An independent, open-source atlas for exploring reported encounters and reading the accounts behind them.</p>
        <Link className="ar-link" to="/sources">Browse the collections <LuArrowRight/></Link>
      </div>
      <img src={mountains} alt="Illustration of a lone figure looking across a mountain valley at sunrise"/>
    </header>

    <section className="project-essay">
      <div>
        <h2>Why I built this</h2>
        <p>Brandon Chambers<br/>Software engineer</p>
      </div>
      <div>
        <p>People’s lives have been disrupted, sometimes permanently, by encounters they never asked for. I’m one of them.</p>
        <p>Accounts are scattered across books, forums and separate archives. It’s hard to follow a place, compare details and get back to a witness’s own words.</p>
        <p>I’ve spent more than 20 years building web platforms. I built this one because the community deserves better tools to preserve and understand this information.</p>
      </div>
    </section>

    <section className="project-essay">
      <h2>How to read the records</h2>
      <div>
        <p>Start with an account in the <Link to="/bobbie-short">Bobbie Short collection</Link> or open <Link to="/field-notes">Field notes</Link> to read a report from the map. Each collection has its own history, terminology and gaps.</p>
        <p>Two witnesses can describe the same encounter. One account can cover years of activity. We keep those distinctions visible and count each source separately. Dates and locations reflect what the sources support, and the project does not independently verify encounters.</p>
        <p>In <Link to="/patterns">Patterns</Link>, choose a month or a terrain feature to see which reports make up the count. A cluster can reflect where people publish reports as much as where they describe encounters.</p>
      </div>
    </section>

    <section className="project-essay">
      <h2>Keep the archive open</h2>
      <div>
        <p>Community support keeps the map free to explore. You can help with hosting, suggest corrections or contribute code for the next round of research tools.</p>
        <SupportLinks/>
      </div>
    </section>
  </article>
}

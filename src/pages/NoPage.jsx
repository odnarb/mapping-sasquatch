import { Link } from 'react-router'
import { LuArrowRight } from 'react-icons/lu'
import coast from '../atlas/art/beach.png'

export default function NoPage() {
  return <section className="project-story">
    <div className="project-spread">
      <div>
        <h1>Page not found</h1>
        <p>This link may be out of date. Explore the map or look for the account in the <Link to="/sources">source collections</Link>.</p>
        <Link className="ar-action" to="/">Back to Atlas <LuArrowRight/></Link>
      </div>
      <img src={coast} alt="Illustration of Shi Shi Beach at night"/>
    </div>
  </section>
}

import { LuArrowUpRight } from 'react-icons/lu'
import { SiGithub, SiGofundme } from 'react-icons/si'

const campaign = import.meta.env.VITE_GOFUNDME_URL?.trim()
const hasCampaign = /^https:\/\/(www\.)?gofundme\.com\/f\/[\w-]+\/?$/.test(campaign)

export default function SupportLinks() {
  return <div className="project-links">
    {hasCampaign ? <a className="ar-action" href={campaign} target="_blank" rel="noopener noreferrer">
      <SiGofundme aria-hidden/>Support on GoFundMe <LuArrowUpRight aria-hidden/>
    </a> : <span className="funding-pending"><SiGofundme aria-hidden/>GoFundMe campaign in preparation</span>}
    <a className="ar-outline" href="https://github.com/odnarb/mapping-sasquatch" target="_blank" rel="noopener noreferrer">
      <SiGithub aria-hidden/>View on GitHub <LuArrowUpRight aria-hidden/>
    </a>
  </div>
}

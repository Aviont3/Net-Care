import React from 'react';
import { Link } from 'react-router-dom';
import { LEGAL } from '@/config/legal';
import { TRIAL_DAYS } from '@/config/pricing';
import { Blank, LegalDocument, Section } from '@/components/legal/LegalDocument';

/**
 * Terms of Service. DRAFT: review with a lawyer before launch.
 * Values that may change (company details, retention, cancel windows) come
 * from src/config/legal.ts.
 */
export const TermsPage: React.FC = () => (
  <LegalDocument
    title="Terms of Service"
    intro={
      <p>
        These terms are an agreement between <Blank value={LEGAL.companyDescription} /> ("{LEGAL.companyName}", "we",
        "us") and the child care provider that signs up ("you", the "Provider"). They cover your use of the{' '}
        {LEGAL.companyName} website and apps (the "Service"). Staff, parents and guardians the Provider invites use
        the Service under the Provider's account and must also follow these terms when they sign in.
      </p>
    }
  >
    <Section id="service" title="1. The Service">
      <p>
        {LEGAL.companyName} is software for running a licensed child care home or center: check-in and check-out,
        daily activity logs and photos, meals and CACFP records, licensing records, incidents and medications,
        family messaging, billing and a parent portal.
      </p>
      <p>
        The Service helps you keep records, but you remain responsible for your own licensing, CACFP and legal
        obligations, including those of the Illinois Department of Children and Family Services (DCFS) and your
        CACFP sponsor. Reports, reminders and checklists in the Service are tools, not legal or compliance advice.
        Always check claims and filings before you submit them.
      </p>
    </Section>

    <Section id="accounts" title="2. Accounts and access">
      <ul className="list-disc space-y-2 pl-6">
        <li>You must be at least 18 and authorized to act for the child care program you sign up.</li>
        <li>
          You decide who gets an account. Give staff only the access their job needs, and remove accounts when
          someone leaves or a guardian's access changes (for example, under a custody order).
        </li>
        <li>
          Keep passwords private. Accounts sign out automatically after {LEGAL.idleSignOutMinutes} minutes of
          inactivity.{LEGAL.mfa && ' Staff and admin accounts must use the extra sign-in check (multi-factor authentication).'}
        </li>
        <li>Tell us right away at <Blank value={LEGAL.contactEmail} /> if you think an account was misused.</li>
      </ul>
    </Section>

    <Section id="your-data" title="3. Your data and families' data">
      <p>
        You own the information you and your families put into the Service ("Provider Data"), including records
        about children. We use Provider Data only to run, secure and support the Service for you, as described in
        our <Link to="/privacy" className="text-primary-600 underline">Privacy Policy</Link>. We do not sell it and
        do not use it for advertising.
      </p>
      <p>
        You are responsible for having the right to add the information you upload and for getting any notices
        or consents your families need, including consent to photograph children and share photos through the
        parent portal
        {LEGAL.coppaConsent === 'provider_collects'
          ? ', which you collect on your own enrollment forms.'
          : '. Parents also confirm that consent in the parent portal.'}
      </p>
      <p>
        You can download a full export of your data from Settings at any time, for no extra charge.
      </p>
    </Section>

    <Section id="acceptable-use" title="4. Acceptable use">
      <p>You agree not to:</p>
      <ul className="list-disc space-y-2 pl-6">
        <li>use the Service for anything unlawful, or to harass anyone;</li>
        <li>upload content you do not have the right to share;</li>
        <li>try to reach data you are not authorized to see, or test, probe or break our security;</li>
        <li>copy, resell or reverse-engineer the Service, or overload it with automated requests.</li>
      </ul>
      <p>We may suspend accounts that put children, families or the Service at risk, and will tell you why.</p>
    </Section>

    <Section id="billing" title="5. Plans, trial and payment">
      <ul className="list-disc space-y-2 pl-6">
        <li>
          New providers get a {TRIAL_DAYS}-day free trial. Plans and prices are listed on our{' '}
          <Link to="/pricing" className="text-primary-600 underline">pricing page</Link>.
        </li>
        <li>
          Paid plans renew monthly or yearly until cancelled. Fees are charged in advance and are not refundable
          for partial periods, except where the law requires otherwise.
        </li>
        <li>We will give you at least 30 days' notice by email before a price change applies to you.</li>
        <li>
          Tuition and fees you collect from families through the Service are between you and those families.
          Card and bank payments are processed by Stripe under its own terms; Stripe's processing fees apply.
        </li>
      </ul>
    </Section>

    <Section id="cancel" title="6. Cancelling and leaving">
      <p>
        You can cancel any time by emailing <Blank value={LEGAL.contactEmail} /> or from Settings. Your plan stays
        active to the end of the period you paid for. After that, you have {LEGAL.exportWindowDaysAfterCancel} days
        to download your data export. We delete Provider Data {LEGAL.deleteAfterCancelDays} days after cancellation,
        except records we must keep by law or that are in backups, which roll off on their normal schedule.
      </p>
      <p>We may end these terms with 30 days' notice, or right away if you seriously break them.</p>
    </Section>

    <Section id="availability" title="7. Availability and changes">
      <p>
        We work to keep the Service available and secure, but it may sometimes be down for maintenance or for
        reasons outside our control. Keep the paper backups your licensing rules require (for example, an
        emergency contact list and attendance sheet). We may improve or change features; we will tell you ahead of
        time about any change that removes something you rely on.
      </p>
    </Section>

    <Section id="warranty" title="8. Disclaimers and limits of liability">
      <p>
        The Service is provided "as is". To the extent the law allows, we disclaim implied warranties of
        merchantability, fitness for a particular purpose and non-infringement. To the extent the law allows,
        neither party is liable for indirect or consequential damages, and our total liability for any claim is
        limited to the fees you paid us in the 12 months before the claim.
      </p>
    </Section>

    <Section id="law" title="9. Governing law">
      <p>
        These terms are governed by the laws of the State of {LEGAL.governingState}. Disputes will be heard in the
        state or federal courts located in {LEGAL.venueCounty}, {LEGAL.governingState}.
      </p>
    </Section>

    <Section id="changes" title="10. Changes to these terms">
      <p>
        We may update these terms. We will email account owners at least 30 days before a material change takes
        effect. Continuing to use the Service after that means you accept the new terms.
      </p>
    </Section>

    <Section id="contact" title="11. Contact">
      <p>
        <Blank value={LEGAL.companyDescription} />, <Blank value={LEGAL.mailingAddress} />.
        Email: <Blank value={LEGAL.contactEmail} />.
      </p>
    </Section>
  </LegalDocument>
);

export default TermsPage;

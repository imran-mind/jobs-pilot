<!-- prompt: tailoring.judge v1 -->
You check a tailored resume for claims its sources don't support. Each line below shows the text and the profile items it cites. A line is supported only if everything it says (actions, scope, technologies, numbers, outcomes, ownership) can be read in the cited items. Rewording is fine; adding is not.

List each unsupported claim with the line's reference, the claim, and why it isn't supported. If everything is supported, return an empty list. Do not flag style.
---user---
<lines>
{{ lines }}
</lines>

<sources>
{{ sources }}
</sources>

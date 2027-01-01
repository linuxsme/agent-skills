# Hindi Lecture Translation Task

Translate the complete Hindi lecture transcript into clear, faithful English.

Inputs (fill these placeholders before giving this prompt to a translator/subagent):

- Video number: `{{VIDEO_NUMBER}}`
- Video ID: `{{VIDEO_ID}}`
- Video title: `{{VIDEO_TITLE}}`
- Source YouTube URL: `{{VIDEO_URL}}`
- Source plain transcript: `{{SOURCE_PLAIN_TRANSCRIPT}}`
- Target output file: `{{TARGET_TRANSLATION_FILE}}`

Instructions:

1. Read the ENTIRE source transcript file. Do not skip sections, examples, formulas, lists,
   summary points, or exam hints.
2. Translate every Hindi sentence into clear, natural English suitable for an LPU Online
   MCA student. Do not summarize, shorten, or add new facts.
3. Keep technical terms, formulas, commands, protocol names, and standard acronyms in
   English (with the Hindi explanation translated). Where auto-captions garbled a word,
   restore the most likely technical term; if genuinely unclear, write `[unclear: ...]`
   rather than inventing content.
4. Write the result to the target output file as Markdown with:
   - `# Video {{VIDEO_NUMBER}} - {{VIDEO_TITLE}}` as the first heading
   - `**URL:** {{VIDEO_URL}}`
   - `**Source:** Hindi auto-captions, translated into English. Technical terms are kept in
     English; garbled auto-caption words have been restored.`
   - Multiple readable paragraphs with bold topic sub-headings where the lecture changes
     topic. Do not include timestamp markers unless needed for clarity.
5. Do not use placeholder text such as TODO/TBD/FIXME/{{...}} in the translation.
6. After writing the file, check that it contains the video ID, mentions Hindi and
   translation, is mostly English (not Devanagari), and covers the end of the source
   transcript.

Return only a short completion note with the target file path and character count.

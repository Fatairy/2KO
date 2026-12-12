type Section = 'Shipments' | 'Contacts' | 'Emails' | 'Replies' | 'Sources' | 'History' | 'Settings' | 'Pumps' | 'Conflicts' | 'Timeline';

export function PageHead({ title, lead }: { title: Section; lead: string }) {
  return (
    <header className="page-head">
      <div>
        <h1>{title}</h1>
        <p>{lead}</p>
      </div>
      {title === 'Shipments' || title === 'Timeline' ? (
        <span className="port-scene" aria-hidden="true" />
      ) : (
        <svg className="section-scene" viewBox="0 0 240 108" fill="none" aria-hidden="true">
          <circle cx="163" cy="54" r="43" fill="#c7e4fa" />
          <circle cx="195" cy="33" r="18" fill="#ffb578" />
          <path d="M8 70c94 0 32-64 60-51s-57 68 69 61" stroke="#5186ae" strokeDasharray="4 4" />
          <path d="M94 91h124m-83 5h56" stroke="#8dbbdf" strokeWidth="2" strokeLinecap="round" />
          {title === 'Pumps' ? (
            <g stroke="#163c60" strokeWidth="4" strokeLinejoin="round">
              <path d="M126 80V39h58V22h18v39h-36v19z" fill="#599fcf" />
              <circle cx="137" cy="57" r="29" fill="#3076ac" />
              <circle cx="137" cy="57" r="19" fill="#d9efff" />
              <path d="M137 38q-12 10 0 19t0 19m-19-19q10 12 19 0t19 0m-81 0h43m-13 30h83m-9-65h29" />
              <circle cx="137" cy="57" r="4" fill="#ffb578" />
            </g>
          ) : title === 'Contacts' || title === 'Emails' || title === 'Replies' ? (
            <g transform="rotate(-8 150 54)">
              <path fill="#215681" d="M109 45l39-26 40 26v40h-79z" />
              <rect x="119" y="26" width="60" height="48" rx="3" fill="#fff" />
              <path d="M130 37h31m-31 7h40m-40 7h23" stroke="#92bad8" strokeWidth="3" />
              <path fill="#559dd1" d="M109 45l79 40V45l-79 40z" />
              <path fill="#3076ac" d="M109 85l39-26 40 26z" />
              <g transform={title === 'Replies' ? 'translate(398 0) scale(-1 1)' : undefined}>
                <path d="M181 56h34m-12-12 12 12-12 12" stroke="#102f50" strokeWidth="5" strokeLinecap="round" strokeLinejoin="round" />
              </g>
            </g>
          ) : (
            <>
              <path fill="#285e88" d="M104 32h31l9 8h44v46h-84z" />
              <path fill="#fff" d="M116 25l56-7 7 56-56 7z" />
              <path d="M126 34l34-4m-33 12 38-4m-37 12 22-2" stroke="#91badb" strokeWidth="3" />
              <path fill="#478dc1" d="M104 86l9-31h81l-9 31z" />
              <circle cx="180" cy="62" r="19" stroke="#123958" strokeWidth="4" fill="#f6fbff" />
              {title === 'History' && <path d="M180 50v12l9 5" stroke="#215681" strokeWidth="3" />}
              {title === 'Conflicts' && <path d="M170 58h20m-20 8h20m-16 6 12-20" stroke="#215681" strokeWidth="3" strokeLinecap="round" />}
              {title === 'Sources' && <path d="M194 76l13 13" stroke="#123958" strokeWidth="7" strokeLinecap="round" />}
              {title === 'Settings' && <path d="M168 73a12 10 0 0 1 24 0 16 16 0 0 1-24 0m6-16a6 6 0 1 0 12 0 6 6 0 1 0-12 0" fill="#215681" />}
            </>
          )}
        </svg>
      )}
    </header>
  );
}

export function relationText(t, member) {
  return [t('rel.' + member.relation), member.age ? `${member.age} ${t('fam.years')}` : ''].filter(Boolean).join(', ')
}

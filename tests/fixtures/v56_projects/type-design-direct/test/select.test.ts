import { select } from '../src/select.js';

const user = { id: 7, name: 'Ada', active: true };
const picked = select(user, ['id', 'name'] as const);
const id: number = picked.id;
const name: string = picked.name;
// @ts-expect-error active was not selected
picked.active;
// @ts-expect-error unknown source key
select(user, ['missing'] as const);
// @ts-expect-error id is not a string
const wrong: string = picked.id;
void [id, name, wrong];

'use strict';
const assert=require('node:assert/strict');const math=require('./study-math.js');
const f=math.formula(String.raw`\frac{\sqrt{x^2}}{a_1}+\pi`);assert.match(f,/jm-frac/);assert.match(f,/jm-root/);assert.match(f,/<sup>2<\/sup>/);assert.match(f,/<sub>1<\/sub>/);assert.match(f,/π/);
assert.ok(!math.formula('<img src=x onerror=alert(1)>').includes('<img'));assert.match(math.prose(String.raw`Çözüm: $\frac{1}{2}$`),/jm-frac/);
assert.match(math.formula(String.raw`\sqrt[3]{x}`),/<sup>3<\/sup>√/);assert.match(math.formula(String.raw`\binom{n}{k}`),/jm-binom/);assert.match(math.formula(String.raw`\partial x \in \Omega`),/∂ x ∈ Ω/);
const text='Açıklama',response={text,goal:'solve',scope:'question',work:{steps:[{kind:'final',title:'Cevap',expression:'x=2'}]},verification:{status:'checked',checked:1}};
assert.match(math.render(text,response),/Sorunun cevabı/);assert.match(math.render(text,response),/1 işlem bağımsız/);assert.doesNotMatch(math.render(text,{...response,scope:'selection'}),/jm-step final/);assert.doesNotMatch(math.render('Başka cevap',response),/x=2/);assert.match(math.render(text,{...response,verification:null}),/doğrulanmadı/);console.log('PASS: nested formulas, literal markup, structured steps, selected scope and actual verification evidence');

assert.match(math.render(text,{...response,verification:{status:'checked',checked:1,basis:'typed_arithmetic'}}),/Yazdığın sayısal ifade/);assert.match(math.render(text,response),/tüm çözüm bu denetimle kanıtlanmaz/);

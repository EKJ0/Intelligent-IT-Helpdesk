"""A very small browser for tests: it reads the forms of a page and sends them like static/portal.js.

A renamed field, a missing button or a wrong address therefore fails the test. Scripts do not run here.
"""
import json
from html.parser import HTMLParser


class Page(HTMLParser):
    def __init__(self, browser, url, status=200):
        super().__init__()
        self.browser, self.forms, self.links, self.text = browser, [], [], ''
        self.form = self.select = self.button = None
        response = browser.get(url)
        assert response.status_code == status, (url, response.status_code)
        self.html = response.text
        self.feed(self.html)

    def handle_starttag(self, tag, attributes):
        a = dict(attributes)
        if tag == 'a' and a.get('href', '').startswith('/'):
            self.links.append(a['href'])
        if tag == 'form':
            self.form = dict(attributes=a, fields={}, buttons=[])
            self.forms.append(self.form)
        if self.form is None:
            return
        if tag in ('input', 'textarea', 'select') and 'name' in a:
            kind = 'select' if tag == 'select' else 'textarea' if tag == 'textarea' else a.get('type', 'text')
            field = dict(kind=kind, value=a.get('value', ''), options=[], required='required' in a,
                         type=a.get('data-type') or ('number' if kind == 'number' else None),
                         multiple='multiple' in a, checked='checked' in a, minimum=int(a.get('minlength', 0)))
            self.form['fields'][a['name']] = field
            if tag == 'select':
                field['value'] = None
                self.select = field
        if tag == 'option' and self.select:
            self.select['options'].append(dict(value=a.get('value'), text='', selected='selected' in a))
        if tag == 'button':
            self.button = dict(attributes=a, text='')
            self.form['buttons'].append(self.button)

    def handle_endtag(self, tag):
        if tag == 'form':
            self.form = None
        if tag == 'select':
            self.select = None
        if tag == 'button':
            self.button = None

    def handle_data(self, data):
        self.text += data
        if self.button:
            self.button['text'] += data
        if self.select and self.select['options']:
            option = self.select['options'][-1]
            option['text'] += data

    def buttons(self):
        return [b['text'].strip() for f in self.forms for b in f['buttons']]

    def send(self, button, index=0, status=200, **values):
        """Press a button and expect success or `status`. `index` chooses between forms with the same button."""
        form, pressed = [(f, b) for f in self.forms for b in f['buttons'] if b['text'].strip() == button][index]
        assert not set(values) - set(form['fields']), 'Unknown field'
        data = {}
        for name, field in form['fields'].items():
            value = values.get(name, field['value'])
            if field['kind'] == 'file':
                continue  # Nothing was chosen
            if field['kind'] == 'checkbox':
                data[name] = values.get(name, field['checked'])
                continue
            if field['kind'] == 'select':
                options = [o['text'] if o['value'] is None else o['value'] for o in field['options']]
                if field['multiple']:
                    data[name] = values.get(name, [o for o, x in zip(options, field['options']) if x['selected']])
                    assert set(data[name]) <= set(options)
                    continue
                if value is None:
                    value = next((o for o, x in zip(options, field['options']) if x['selected']), options[0])
                assert str(value) in options, f'{value!r} is not offered in {name}'
            if field['required'] and status == 200:
                assert len(str(value).strip()) >= max(1, field['minimum']), f'{name} is required'
            if field['type'] == 'json':
                data.update(json.loads(value))
            elif field['type'] == 'number':
                data[name] = int(value) if value not in ('', None) else None
            else:
                data[name] = value
        path = pressed['attributes'].get('data-api') or form['attributes']['data-api']
        response = self.browser.post(path, json=data)
        assert response.status_code == status or (status == 200 and response.status_code == 201), (path, response.text)
        return response.json

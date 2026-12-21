"""Compact member-facing Discord text. Topics are plain text and survive bot restarts."""
import re

TOPICS={
 'welcome':'New to Everon? Find the server, join a faction and get into your first match.',
 'roles':'Choose which community updates you want to receive. Select an alert again to turn it off.',
 'account-linking':'Use /link privately. Enter your own code once in game. Check /link-status for availability. Never post codes in chat.',
 'github':'Community source, installation guides and contribution instructions will be available here when published.',
 'github-activity':'Follow changes to the public framework, issue resolutions and automated checks.',
 'releases':'Published framework versions, upgrade instructions and release notes.',
 'roadmap':'Current development priorities and verified milestones. Discuss ideas in developer-chat.',
 'developer-chat':'Discuss the API, Brain and Workbench tools with other developers.',
 'framework-help':'Get setup help. Share your version and a short error excerpt. Remove credentials and player details first.',
 'event-announcements':'Scheduled community sessions and sign-ups. Choose Event Notifications in roles for reminders.',
 'event-discussion':'Meet your squad, ask about upcoming events and suggest sessions.',
 'playtests':'Find upcoming tests, volunteer and share feedback. Choose Playtest Notifications in roles for invitations.',
 'supporter-board':'Voluntary contributions support hosting, maintenance and development. Recognition is opt-in. Individual amounts stay private.',
 'supporter-lounge':'A place for supporters to chat and share ideas for the community.',
 'command-broadcast':'Official server announcements. Follow releases for published updates and github-activity for development news.'
}

def panels(h,settings):
    def ref(key):
        return '<#'+str(h['channels'][key])+'>'
    return {
        'welcome':('**Welcome to Conflict Operations**\n*Cold War. Two sides. One island.*\n\n'
                   'Search **Conflict Operations** in Arma Reforger and join **Everon**.\n'
                   'Choose a faction, join a squad and select **Default** at an available spawn.\n\n'
                   '<#'+str(settings['handbooks']['publicChannelId'])+'> · <#'+str(settings['channels']['live_health'])+'>\n'
                   +ref('roles')+' · <#'+str(settings['channels']['tickets'])+'>'),
        'roles':'**Choose your notifications**\nSelect the updates you want. Press a button again to unsubscribe.'
    }

def normal_size(text):
    def title(match):
        t=match[1].strip().replace(' // ',' · ')
        if t.isupper():
            t=' '.join(x if x in {'AI','CO','US','USSR','PC','API','WCS','FPS','GM','HQ'} else x.capitalize() for x in t.split())
        return '**'+t.strip('*')+'**'
    return re.sub(r'^#{1,3}\s+([^\n]+)',title,text,flags=re.M)

def assert_text(body):
    if not body or len(body)>2000 or re.search(r'(?m)^\s*#{1,3}\s|@everyone|@here|<@',body):
        raise ValueError('NOT_COMPACT')
    return body

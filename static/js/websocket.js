var socket;

var loadingFlag=0;

var open_conversations_list=[];

var chat_focused=false;

var current_id=0;
function load_list(num,data)
{
    let temp=usrChatLists[num]
    temp.innerHTML="";
    let tempdata;
    let funcname=num==0?"load_chat":"create_chat"
    if(num==0)
    { 
        console.log("Data here :" + data);
        
        tempdata=JSON.parse(data).conversations;

        
    }
    else
    {
        tempdata=data.users;
    }
    for(let i=0;i<tempdata.length;i++)
    {
        if(num==0)
        {
            open_conversations_list.push(tempdata[i].user_id)
        }
        else
        {
            if(open_conversations_list.includes(tempdata[i].user_id))
            {

                continue;
            }
        }
        temp.appendChild(createElementFromHTML(get_listing(tempdata[i].user_id,tempdata[i].username,funcname)))
    }
    if(num==0)
    {
        if(tempdata.length>0)
        {
            document.getElementsByClassName("chat-opt")[0].click()
        }
        socket.emit('get_all_users');
    }
    
}

function get_listing(id,username,funcname)
{
    let temp=`<div class="chat-opt" data-id=${id} onclick='${funcname}(${id},"${username}",this)'><div class="opt-usr">${username}</div></div>`
    return temp
}

function createElementFromHTML(htmlString) {
    var div = document.createElement('div');
    div.innerHTML = htmlString.trim();
  
  
    return div.firstChild;
  }


function create_chat(id,username,current_element)
{
    if(!isElementListed(id))
    {
        let temp=createElementFromHTML(get_listing(id,username,"load_chat"))
        chatpagetoggle[0].click()
        prependChild(usrChatLists[0],temp)
        temp.click()
        // hideLoader()
    }
    else
    {
        chatpagetoggle[0].click()
        findElementByUserIdandClick(id)
    }
    current_element.remove()
}




async function load_chat(id,username)
{
    showLoader("Opening Chat");
    console.log("Clicked and reached here");
    document.getElementsByClassName("chat-title")[0].innerHTML=username;
    sendMessage.dataset.id=id;
    chat_focused=true;
    findElementByUserIdandFocus(id)
    chatDisplay.innerHTML="";
    socket.emit('get_messages', { user_id: id });
    //load data
    
}

var sending=false;
async function send_message(event)
{
    let value=chatInput.value;
    if(value&&!sending)
    {
        chatInput.value=""
        sending=true;
        sendMessage.style="opacity:0.2;cursor:not-allowed;"
        let tmpid=sendMessage.dataset.id;
        socket.emit('send_message', { recipient_id: tmpid ,message:value});
    }
    
}

function isElementListed(id)
{
    const elements = usrChatLists[0].getElementsByClassName("chat-opt");

    let ret=false;
    for (let element of elements) {
        console.log(element.dataset["id"]);
        
        if (element.dataset["id"] == id.toString()) {
            ret=true;
        }
    }

    return ret; 
}

function findElementByUserIdandClick(userId) 
{
    
    const elements = usrChatLists[0].getElementsByClassName("chat-opt");

    
    for (let element of elements) {
        console.log(element.dataset["id"]);
        
        if (element.dataset["id"] == userId.toString()) {
            element.click()
        }
        
    }

}

function findElementByUserIdandFocus(userId) 
{
    
    const elements = usrChatLists[0].getElementsByClassName("chat-opt");

    
    for (let element of elements) {
        console.log(element.dataset["id"]);
        
        if (element.dataset["id"] == userId.toString()) {
            element.classList.add("focused")
        }
        else
        {
            element.classList.remove("focused")
        }
    }

    return undefined; 
}

function prependChild(parent, newChild) {
    if (parent.firstChild) {
        parent.insertBefore(newChild, parent.firstChild);
    } else {
        parent.appendChild(newChild);
    }
}

function display_message(data)
{
    
    
    let temp=document.createElement('div');
    temp.classList.add("message")
    if(current_id==data.sender_id)
    {
        //display user side
        temp.classList.add("u1")
    }
    else
    {
        //display reciever side
        temp.classList.add("u2")
    }
    temp.innerText=data.message;
    chatDisplay.appendChild(temp);
    temp.scrollIntoView({
        behavior: "smooth",
        block: "center",    
        inline: "nearest"   
      });
}

function loadSocket()
{
    showLoader("Initialising")

    socket = io("ws://localhost:8080", {
        transports: ["websocket", "polling"], 
        withCredentials: true        // Ensure cookies are sent
    });

    // WebSocket connection established
    socket.on('connected', async function (data) {
   
        
        current_id=data.id;
        loadingFlag=0;
        console.log(data.message);
        switch_page(1);
        socket.emit('get_open_conversations');   
        
    });


    //Websocket load all open conversations
    socket.on('open_conversations_response', function (data) {
        load_list(0,data)

        
        
        
    }); 

     //WebSocket load list of all users
     socket.on('all_users_response', function (data) {
        load_list(1,data)
        
        if(loadingFlag==0)
        {
            loadingFlag++;
            hideLoader()
        }
    });

    // WebSocket error handling
    socket.on('error', function (data) {
        console.log(data);
        
        if(data.status==-1)
        {
            socket.disconnect()
            //no authorisation
            hideLoader()
        }
        
        
    });

    // Listen for messages from the server
    socket.on('messages', function (data) {
        chatDisplay.innerHTML=""
        console.log(data);
        

        let temp=JSON.parse(data).messages


        
        
        for(let i=0;i<temp.length;i++)
        {

            if(!(current_id==0))
            {
                console.log("comes here");
                display_message(temp[i])
            }
        }
        hideLoader()
        
        
    });


    socket.on('message_sent', function (data) {
       
        display_message({message:data.message,sender_id:current_id})
        sending=false
        sendMessage.style=""
    });

    socket.on('receive_message', function (data) {
       if(data.sender_id==sendMessage.dataset.id)
       {
        display_message(data)
       }
        
    });

    // Handle WebSocket disconnection
    socket.on('disconnect', function () {
        console.log("Disconnected from WebSocket");
        
    });
}
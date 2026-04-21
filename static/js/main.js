var togglepage;
var mainbtn;

var signuser;
var signpass;

var pages;
var chatpagetoggle;
var chatSections;
var chatList;

var usrChatLists;

var chatDisplay;
var sendMessage;

var chatInput;


let deferredPrompt;


// Listen for the 'beforeinstallprompt' event
window.addEventListener('beforeinstallprompt', (e) => {
    window.addEventListener('beforeinstallprompt', (e) => {
        console.log('Default install prompt triggered.');
      });
});

// Trigger the install prompt
function installPWA() {
  if (deferredPrompt) {
    deferredPrompt.prompt(); // Show the install prompt
    deferredPrompt.userChoice.then((choiceResult) => {
      if (choiceResult.outcome === 'accepted') {
        console.log('User accepted the install prompt');
      } else {
        console.log('User dismissed the install prompt');
      }
      deferredPrompt = null; // Clear the saved prompt
    });
  }
}



window.onload=async ()=>
{

pages=document.getElementsByClassName("page")
togglepage=document.getElementsByClassName("sign-up")[0];

mainbtn=document.getElementsByClassName("ev-btn")[0];
mainbtn.addEventListener('click',button_event);

signuser=document.getElementById("sign-user")
signpass=document.getElementById("sign-pass")

chatSections=document.getElementsByClassName("chatl-page");
chatpagetoggle=document.getElementsByClassName("cpage-toggle");
chatList=document.getElementsByClassName("chat-list")[0];
chatDisplay=document.getElementsByClassName("chat-messages")[0];
sendMessage=document.getElementById("send-message");
sendMessage.addEventListener("click",send_message);


document.getElementById("sign-pass").addEventListener("keypress",function(event){
    if (event.key === 'Enter') {
        button_event()
    }
})

chatInput=document.getElementsByClassName("chat-input")[0];
chatInput.addEventListener('keydown', function (event) {
    if (event.key === 'Enter') {
        send_message()
    }
});

if (window.innerWidth < 768) {
    chatList_toggle()
} 

usrChatLists=document.getElementsByClassName("usrchat-list");


loadSocket()
}

function login_page(event)
{
    //switch from login page to sign up page
    togglepage.classList.toggle("login")
}

function switch_page(num)
{
    num=parseInt(num)
    pages[num].classList.toggle("hidden")
    pages[+!num].classList.toggle("hidden")
}



function chatList_page(num)
{
    chat_focused=false;
    num=parseInt(num)
    chatpagetoggle[num].classList.add("selected")
    chatpagetoggle[+!num].classList.remove("selected")
    if(num==0)
    {
        Array.prototype.forEach.call(chatSections,page => page.classList.remove("next-page"))
        let temp=usrChatLists[0].getElementsByClassName("chat-opt")
        if(temp.length>0)
        {
            temp[0].click()
        }
    }
    if(num==1)
    {
        Array.prototype.forEach.call(chatSections,page => page.classList.add("next-page"))

    }
}

function chatList_toggle(event)
{
    const parent = document.getElementsByTagName("body")[0]
   if(chatList.classList.toggle("inactive"))
   {
        parent.style.setProperty('--toggle-margin', '0px');
   }
   else
   {
        
        parent.style.setProperty('--toggle-margin', getComputedStyle(chatList).width);
   }
}

async function button_event(event)
{
    
    if(signuser.value&&signpass.value)
    {
        let pass=signpass.value;
        showLoader()
        if(togglepage.classList.contains("login"))
            {
                let details={username:signuser.value,password:pass}
                //login part
                create_apiRequest("http://localhost:8080/api/login","POST",async (res)=>{
                    console.log(res);
                    
                    if(res.status==0)
                    {
                        showPopup("Successful","Login successfully",true,2000)
                        location.reload()
                    }
                    
                    
                },(res)=>{
                    console.log(res);
                    if(res==409)
                    {
                        showPopup("Unsuccessful","No Account with username "+signuser.value,false,2000)
                    }
                    if(res==401)
                    {
                        showPopup("Unsuccessful","Incorrect Details",false,2000)
                    }
                    if(res==400)
                    {
                        showPopup("Unsuccessful","Please fill out the fields",false,2000)
                    }
                    if(res==500)
                    {
                        showPopup("Unsuccessful","Unexpected Error Occured",false,2000)
                    }
                
                    
                },details)
                
            }
            else
            {
                
                let details={
                    username:signuser.value,
                    password:pass, 
                }
                //sign up part
                create_apiRequest("http://localhost:8080/api/signup","POST",async (res)=>{
                    if(res.status==0)
                    {
                        showPopup("Successful","Signed up successfully",true,2000)
                        location.reload()
                     
                    }
                    
                },(res)=>{
                    if(res==409)
                    {
                        showPopup("Unsuccessful","Username Already Exists",false,2000)
                    }
                    if(res==400)
                    {
                        showPopup("Unsuccessful","Please fill out the fields",false,2000)
                    }
                    if(res==500)
                    {
                        showPopup("Unsuccessful","Unexpected Error Occured",false,2000)
                    }
                    
                },details)
            }
    }
    else
    {
        showPopup("Enter valid details","Please make sure the username or password is not empty.",false,2000)
    }
    
}

async function logout()
{
    showLoader("Logging out")
    create_apiRequest("http://localhost:8080/api/logout","GET",(res)=>{
        if(res.status==0)
        {
            hideLoader()
            location.reload()
        }
    },res=>{})
}




async function create_apiRequest(url, method, onloadHandler, onErrorHandler, sendData) { //api request blueprint which follows standarised procedure of handling response and errors for ease of use
    try {
        
        let options = {
            method: method,
            headers: {
                'Accept': 'application/json',
            },
            
        };
  
        if (method !== "GET") {
            options.headers['Content-Type'] = 'application/json';
            options.body = JSON.stringify(sendData);
        }

        
        const response = await fetch(url, options);

        
        let res;
        const textResponse = await response.text();
        try {
            res = JSON.parse(textResponse.trim());
        } catch (e) {
            res = textResponse; 
        }

      
        if (response.status === 200) {
            onloadHandler(res);
        } else {
            onErrorHandler(response.status);
        }
    } catch (error) {
        console.log("Error occured : "+error);
        
        onErrorHandler(error);
    }
}


//pop-up functions

function showLoader(title) {
    if(!title)
    {
        title='Now loading'
    }
    Swal.fire({
      title: title,
      allowEscapeKey: false,
      allowOutsideClick: false,
      customClass: {
        popup: 'custom-pop-bkgclr',
        header: 'custom-pop-color',
        title: 'custom-pop-color',
        loader: 'custom-pop-borderclrvar',
      },
      didOpen: () => {
        Swal.showLoading();
      }
    });
}
function hideLoader() {
    Swal.close();
    Swal.fire({
      title: 'Finished!',
      icon: 'success',
      iconColor: '#1d8cf8',
      timer:1000,
      showConfirmButton: false,customClass: {
        popup: 'custom-pop-bkgclr',
        header: 'custom-pop-color',
        title: 'custom-pop-color',
        loader: 'custom-pop-borderclr',
      }
    });
}



function showPopup(title,text,success,timer) {
    Swal.close(); 
    let icon=success?"success":"error"
    Swal.fire({
      title: title,
      text: text,
      icon: icon, 
      iconColor: '#1d8cf8',
      timer:timer,
      showConfirmButton: false,
      customClass: {
        popup: 'custom-pop-bkgclr',
        header: 'custom-pop-color',
        title: 'custom-pop-color',
        text:"custom-pop-colorw",
        loader: 'custom-pop-borderclr',
      }
    });
}